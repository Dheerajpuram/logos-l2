"""
Universal CSV Dashboard Handler
================================
Works with ANY CSV/Excel file.

Two modes:
  1. SIMPLE  — no/vague query → auto-profiles the DataFrame and picks the 4 best charts
  2. DETAILED — explicit query  → parses column/chart-type hints from the query first,
                                   falls back to auto-profile for remaining slots.
"""

import os
import re
import json
import uuid

import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from langchain_community.chat_models import ChatOllama
from utils import generate_forecast_plot

# ─────────────────────────────────────────────────────────────────
#  Constants
# ─────────────────────────────────────────────────────────────────

# Column name fragments that are useless for charting
_JUNK_RE = re.compile(
    r'\b(id|code|zip|postal|phone|row|index|key|uuid|hash|url|email|ip|lat|lon|longitude|latitude)\b',
    re.IGNORECASE,
)

# Max unique values a categorical column may have to be useful in a chart
_MAX_CAT_CARDINALITY = 30

# ─────────────────────────────────────────────────────────────────
#  DataFrame profiling
# ─────────────────────────────────────────────────────────────────

def _profile(df: pd.DataFrame) -> dict:
    """
    Analyse the DataFrame and return typed column lists.
    Junk numeric columns (IDs, postal codes, etc.) are filtered out.
    """
    date_cols, cat_cols, num_cols = [], [], []

    for col in df.columns:
        s = df[col]

        # Try to parse as datetime
        if s.dtype == object or 'date' in col.lower() or 'time' in col.lower():
            try:
                parsed = pd.to_datetime(s, errors='raise', infer_datetime_format=True)
                if parsed.notna().sum() > len(df) * 0.5:
                    date_cols.append(col)
                    continue
            except Exception:
                pass

        if pd.api.types.is_numeric_dtype(s):
            if _JUNK_RE.search(col):
                continue                  # skip junk
            if s.nunique() < 2:
                continue                  # constant column
            num_cols.append(col)
        elif s.dtype == object or hasattr(s, 'cat'):
            n_unique = s.nunique()
            if n_unique < 2 or n_unique > _MAX_CAT_CARDINALITY:
                continue                  # too uniform or too sparse
            cat_cols.append(col)

    return {'date': date_cols, 'cat': cat_cols, 'num': num_cols}


# ─────────────────────────────────────────────────────────────────
#  Universal auto-chart selection (SIMPLE mode)
# ─────────────────────────────────────────────────────────────────

def _auto_configs(df: pd.DataFrame, profile: dict) -> list:
    """
    Given a DataFrame profile, return exactly 4 chart configs that make
    sense for ANY dataset — date finance, HR, medical, sales, survey, etc.
    """
    date_cols = profile['date']
    cat_cols  = profile['cat']
    num_cols  = profile['num']

    configs = []
    used_cols = set()

    # ── Rule 1: Line chart on first date × most varied numeric ───────────────
    if date_cols and num_cols:
        d = date_cols[0]
        n = num_cols[0]            # first numeric (usually the main KPI)
        configs.append({'type': 'line', 'columns': [d, n], 'title': f'{n} over Time'})
        used_cols.update([d, n])

    # ── Rule 2: Bar chart on first low-cardinality category × top numeric ────
    remaining_num = [c for c in num_cols if c not in used_cols]
    remaining_cat = [c for c in cat_cols  if c not in used_cols]

    if remaining_cat and remaining_num:
        cat = remaining_cat[0]
        n   = remaining_num[0]
        configs.append({'type': 'bar', 'columns': [cat, n], 'title': f'{n} by {cat}'})
        used_cols.update([cat, n])
    elif remaining_cat:
        cat = remaining_cat[0]
        configs.append({'type': 'bar', 'columns': [cat], 'title': f'Count by {cat}'})
        used_cols.add(cat)

    # ── Rule 3: Pie chart on second category ─────────────────────────────────
    remaining_cat2 = [c for c in cat_cols if c not in used_cols]
    remaining_num2 = [c for c in num_cols  if c not in used_cols]

    if remaining_cat2:
        cat2 = remaining_cat2[0]
        n2   = remaining_num2[0] if remaining_num2 else None
        cfg  = {'type': 'pie', 'columns': [cat2], 'title': f'Distribution of {cat2}'}
        if n2:
            cfg['columns'].append(n2)
            cfg['title'] = f'{n2} Share by {cat2}'
        configs.append(cfg)
        used_cols.add(cat2)
        if n2: used_cols.add(n2)
    elif remaining_cat:
        # reuse first cat without the numeric for a pure count pie
        configs.append({'type': 'pie', 'columns': [remaining_cat[0]],
                        'title': f'Distribution of {remaining_cat[0]}'})

    # ── Rule 4: Scatter of two unused numerics ────────────────────────────────
    remaining_num3 = [c for c in num_cols if c not in used_cols]
    if len(remaining_num3) >= 2:
        configs.append({'type': 'scatter',
                        'columns': [remaining_num3[0], remaining_num3[1]],
                        'title': f'{remaining_num3[1]} vs {remaining_num3[0]}'})
    elif len(num_cols) >= 2:
        # pick any two numerics (even if already used in other charts)
        n_a, n_b = num_cols[0], num_cols[1]
        if n_a != n_b:
            configs.append({'type': 'scatter',
                            'columns': [n_a, n_b],
                            'title': f'{n_b} vs {n_a}'})
    elif remaining_cat:
        # last resort: another bar
        configs.append({'type': 'bar', 'columns': [remaining_cat[0]],
                        'title': f'Distribution of {remaining_cat[0]}'})

    # ── Pad to 4 if needed ────────────────────────────────────────────────────
    while len(configs) < 4:
        if cat_cols and num_cols:
            configs.append({'type': 'bar', 'columns': [cat_cols[-1], num_cols[-1]],
                            'title': f'{num_cols[-1]} by {cat_cols[-1]}'})
        elif num_cols:
            configs.append({'type': 'bar', 'columns': [num_cols[-1]],
                            'title': f'Distribution of {num_cols[-1]}'})
        else:
            break

    return configs[:4]


# ─────────────────────────────────────────────────────────────────
#  Query-parsing for DETAILED mode
# ─────────────────────────────────────────────────────────────────

# Common English → column-name synonyms
_SYNONYMS = {
    'sales':        ['sales', 'revenue', 'amount', 'income'],
    'profit':       ['profit', 'margin', 'gain', 'net'],
    'discount':     ['discount', 'reduction', 'rebate'],
    'quantity':     ['quantity', 'qty', 'units', 'volume', 'count'],
    'cost':         ['cost', 'expense', 'price', 'cogs'],
    'category':     ['category', 'type', 'class', 'group'],
    'sub-category': ['sub-category', 'subcategory', 'sub_category', 'subtype'],
    'segment':      ['segment', 'division', 'customer type', 'customer segment'],
    'region':       ['region', 'area', 'zone', 'territory'],
    'state':        ['state', 'province'],
    'city':         ['city', 'town', 'municipality'],
    'country':      ['country', 'nation'],
    'date':         ['date', 'order date', 'ship date', 'time', 'period'],
    'ship':         ['ship mode', 'shipping', 'delivery mode'],
    'product':      ['product name', 'product', 'item', 'sku'],
    'gender':       ['gender', 'sex'],
    'age':          ['age', 'years'],
    'department':   ['department', 'dept', 'team', 'division'],
    'salary':       ['salary', 'wage', 'pay', 'compensation'],
    'score':        ['score', 'rating', 'grade', 'result'],
    'value':        ['value', 'amount', 'total'],
}

# Chart-type keyword signatures
_CHART_HINTS = {
    'line':    ['trend', 'over time', 'monthly', 'weekly', 'yearly', 'daily',
                'time series', 'timeline', 'progression'],
    'pie':     ['distribution', 'share', 'proportion', 'percentage', 'breakdown',
                'pie', 'composition'],
    'scatter': ['relationship', 'correlation', 'vs', 'versus', 'impact', 'effect',
                'between', 'scatter', 'influence'],
    'bar':     ['by', 'per', 'each', 'across', 'compare', 'bar', 'column',
                'top', 'rank', 'highest', 'lowest'],
}

def _fuzzy_match(token: str, columns: list) -> str | None:
    """Return the first column whose name contains the token (case-insensitive)."""
    t = token.lower().strip()
    for col in columns:
        if t in col.lower() or col.lower() in t:
            return col
    return None

def _resolve(token: str, columns: list) -> str | None:
    """Try synonym map, then direct fuzzy match."""
    tok_low = token.lower()
    synonyms = _SYNONYMS.get(tok_low, [tok_low])
    for syn in synonyms:
        m = _fuzzy_match(syn, columns)
        if m:
            return m
    return None

def _chart_type_from_phrase(phrase: str) -> str:
    """Rank chart types by keyword hits in the phrase."""
    ph = phrase.lower()
    scores = {ct: sum(kw in ph for kw in kws) for ct, kws in _CHART_HINTS.items()}
    return max(scores, key=scores.get)

def _configs_from_query(query: str, df: pd.DataFrame, profile: dict) -> list:
    """
    Parse the user query phrase-by-phrase to extract explicit chart specs.
    Returns a list of configs with guaranteed-valid column names.
    """
    columns  = df.columns.tolist()
    date_cols = profile['date']
    cat_cols  = profile['cat']
    num_cols  = profile['num']

    # Split into sub-phrases (not on 'and' so 'discount and profit' stays intact)
    phrases = re.split(r'[,;.]|\bshow\b|\bplot\b|\bdisplay\b|\bcreate\b|\bgenerate\b', query.lower())
    phrases = [p.strip() for p in phrases if len(p.strip()) > 4]

    configs = []
    for phrase in phrases:
        ctype = _chart_type_from_phrase(phrase)

        # Tokenise: bigrams first (for two-word col names like 'order date')
        words  = re.findall(r'[\w\-]+', phrase)
        bigrams = [f'{words[i]} {words[i+1]}' for i in range(len(words) - 1)]
        found  = []
        for tok in bigrams + words:
            col = _resolve(tok, columns)
            if col and col not in found:
                found.append(col)

        if not found:
            continue

        # Build config per chart type
        if ctype == 'scatter':
            nums = [c for c in found if c in num_cols]
            # also scan raw phrase for numeric col names
            for nc in num_cols:
                if nc not in nums and nc.lower() in phrase:
                    nums.append(nc)
            if len(nums) >= 2:
                configs.append({'type': 'scatter', 'columns': [nums[0], nums[1]]})
            elif len(nums) == 1 and len(num_cols) >= 2:
                other = next((c for c in num_cols if c != nums[0]), None)
                if other:
                    configs.append({'type': 'scatter', 'columns': [nums[0], other]})

        elif ctype == 'line':
            date_f = next((c for c in found if c in date_cols), None) or (date_cols[0] if date_cols else None)
            num_f  = next((c for c in found if c in num_cols),  None) or (num_cols[0]  if num_cols  else None)
            if date_f and num_f:
                configs.append({'type': 'line', 'columns': [date_f, num_f]})

        elif ctype == 'pie':
            cat_f = next((c for c in found if c in cat_cols), None)
            num_f = next((c for c in found if c in num_cols), None)
            if cat_f:
                cfg = {'type': 'pie', 'columns': [cat_f]}
                if num_f:
                    cfg['columns'].append(num_f)
                configs.append(cfg)

        else:  # bar
            date_f = next((c for c in found if c in date_cols), None)
            cat_f  = next((c for c in found if c in cat_cols and c not in date_cols), None)
            num_f  = next((c for c in found if c in num_cols), None)
            # date col → upgrade to line
            if date_f and num_f:
                configs.append({'type': 'line', 'columns': [date_f, num_f]})
            elif cat_f:
                cfg = {'type': 'bar', 'columns': [cat_f]}
                if num_f:
                    cfg['columns'].append(num_f)
                configs.append(cfg)
            elif num_f:
                configs.append({'type': 'bar', 'columns': [num_f]})

    # Deduplicate
    seen, unique = [], []
    for cfg in configs:
        key = (cfg['type'], tuple(cfg['columns']))
        if key not in seen:
            seen.append(key)
            unique.append(cfg)

    # Sort: line first so it always makes the [:4] cut
    order = {'line': 0, 'pie': 1, 'scatter': 2, 'bar': 3}
    unique.sort(key=lambda c: order.get(c['type'], 9))

    return unique


# ─────────────────────────────────────────────────────────────────
#  Chart rendering helpers
# ─────────────────────────────────────────────────────────────────

def _save_fig(temp_plot_dir: str, prefix: str = 'chart') -> str:
    plt.tight_layout()
    fname = f'{prefix}_{uuid.uuid4()}.png'
    plt.savefig(os.path.join(temp_plot_dir, fname), dpi=100, bbox_inches='tight')
    plt.close()
    return f'/api/plots/{fname}'


def _render_bar(df, cat_col, num_col=None, title=None):
    if num_col and num_col in df.columns and pd.api.types.is_numeric_dtype(df[num_col]):
        data   = df.groupby(cat_col)[num_col].sum().sort_values(ascending=False).head(10)
        ylabel = f'Total {num_col}'
    else:
        data   = df[cat_col].value_counts().head(10)
        ylabel = 'Count'
    ax = data.plot(kind='bar', color='#4C9BE8', edgecolor='white')
    ax.set_title(title or (f'{num_col} by {cat_col}' if num_col else f'Top {cat_col}'),
                 fontsize=13, fontweight='bold')
    ax.set_xlabel(cat_col)
    ax.set_ylabel(ylabel)
    ax.tick_params(axis='x', rotation=45)


def _render_pie(df, cat_col, num_col=None, title=None):
    if num_col and num_col in df.columns and pd.api.types.is_numeric_dtype(df[num_col]):
        data  = df.groupby(cat_col)[num_col].sum().sort_values(ascending=False).head(8)
        label = f'{num_col} Share by {cat_col}'
    else:
        data  = df[cat_col].value_counts().head(8)
        label = f'Distribution of {cat_col}'
    colors = plt.cm.Set3.colors[:len(data)]
    plt.pie(data, labels=data.index, autopct='%1.1f%%', colors=colors,
            startangle=140)
    plt.title(title or label, fontsize=13, fontweight='bold')


def _render_line(df, date_col, num_col, title=None):
    tmp = df[[date_col, num_col]].copy()
    try:
        tmp[date_col] = pd.to_datetime(tmp[date_col], errors='coerce')
        tmp = tmp.dropna(subset=[date_col])
        tmp['_period'] = tmp[date_col].dt.to_period('M').dt.to_timestamp()
        agg = tmp.groupby('_period')[num_col].sum().reset_index()
        plt.plot(agg['_period'], agg[num_col], color='#4C9BE8', linewidth=2,
                 marker='o', markersize=3)
        plt.xlabel('Date')
    except Exception:
        agg = tmp.groupby(date_col)[num_col].sum().reset_index()
        plt.plot(agg[date_col], agg[num_col], color='#4C9BE8', linewidth=2)
        plt.xlabel(date_col)
    plt.title(title or f'{num_col} over Time', fontsize=13, fontweight='bold')
    plt.ylabel(num_col)
    plt.xticks(rotation=45)


def _render_scatter(df, x_col, y_col, title=None):
    if pd.api.types.is_numeric_dtype(df[x_col]) and pd.api.types.is_numeric_dtype(df[y_col]):
        sample = df[[x_col, y_col]].dropna().sample(min(1000, len(df)))
        plt.scatter(sample[x_col], sample[y_col], alpha=0.5, color='#4C9BE8')
        plt.xlabel(x_col)
        plt.ylabel(y_col)
        plt.title(title or f'{y_col} vs {x_col}', fontsize=13, fontweight='bold')
    else:
        # categorical x → treat as bar
        cat = x_col if df[x_col].dtype == object else y_col
        num = y_col if df[x_col].dtype == object else x_col
        _render_bar(df, cat, num if pd.api.types.is_numeric_dtype(df[num]) else None, title=title)


def _render_chart(df: pd.DataFrame, config: dict, temp_plot_dir: str) -> str | None:
    """Render a single chart config and return the plot URL. Returns None on failure."""
    cols  = config.get('columns', [])
    ctype = config.get('type', 'bar')
    title = config.get('title')

    if not cols or not all(c in df.columns for c in cols):
        return None

    try:
        plt.figure(figsize=(10, 6))
        if ctype == 'bar':
            _render_bar(df, cols[0], cols[1] if len(cols) > 1 else None, title=title)
        elif ctype == 'pie':
            _render_pie(df, cols[0], cols[1] if len(cols) > 1 else None, title=title)
        elif ctype == 'line':
            if len(cols) >= 2:
                _render_line(df, cols[0], cols[1], title=title)
            else:
                vc = df[cols[0]].value_counts().sort_index()
                plt.plot(vc.index, vc.values, color='#4C9BE8')
                plt.title(f'Frequency of {cols[0]}', fontsize=13, fontweight='bold')
        elif ctype == 'scatter':
            _render_scatter(df, cols[0], cols[1] if len(cols) > 1 else cols[0], title=title)
        else:
            plt.close()
            return None

        return _save_fig(temp_plot_dir)
    except Exception as e:
        print(f'--- Chart render error ({ctype} {cols}): {e} ---')
        plt.close()
        return None


# ─────────────────────────────────────────────────────────────────
#  Query-complexity classifier
# ─────────────────────────────────────────────────────────────────

_DETAIL_INDICATORS = re.compile(
    r'\b(show|display|plot|create|generate|visualize|by|between|vs|versus|'
    r'trend|distribution|relationship|correlation|over time|monthly|weekly|'
    r'breakdown|compare|across|bar|pie|line|scatter)\b',
    re.IGNORECASE,
)

def _is_detailed_query(query: str) -> bool:
    """
    Returns True if the query has enough specificity to attempt column extraction.
    A vague query like 'dashboard' or 'analyze data' returns False → pure auto-mode.
    """
    hits = len(_DETAIL_INDICATORS.findall(query))
    return hits >= 3   # needs at least 3 chart-related keywords to be 'detailed'


# ─────────────────────────────────────────────────────────────────
#  Main entry point
# ─────────────────────────────────────────────────────────────────

def answer_from_csv(
    query: str,
    selected_files: list[str] = [],
    plotting_intent: bool = False,
    dashboard_intent: bool = False,
    periods: int = 365,
    chart_type: str = 'line',
) -> dict:
    """
    Universal handler for CSV/Excel files.
    Works for ANY dataset — sales, HR, medical, finance, survey, etc.
    """

    # ── Setup ──────────────────────────────────────────────────────────────────
    BASE_DIR       = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    data_dir       = os.path.join(BASE_DIR, 'data')
    temp_plot_dir  = os.path.join(BASE_DIR, 'temp_plots')
    os.makedirs(temp_plot_dir, exist_ok=True)

    if not selected_files:
        return {'error': 'Please select a file to query.'}

    file_name = next((f for f in selected_files if f.lower().endswith(('.csv', '.xlsx', '.xls'))), None)
    if not file_name:
        return {'error': 'No CSV or Excel file was selected.'}

    file_path = os.path.join(data_dir, file_name)
    df = None
    if file_name.lower().endswith(('.xlsx', '.xls')):
        try:
            df = pd.read_excel(file_path)
        except Exception as e:
            return {'error': f'Error reading Excel file: {e}'}
    else:
        # Multi-strategy CSV reader — handles malformed/messy files
        read_strategies = [
            # Strategy 1: standard read
            dict(encoding='utf-8-sig', sep=',', engine='python'),
            # Strategy 2: skip bad lines
            dict(encoding='utf-8-sig', sep=',', engine='python', on_bad_lines='skip'),
            # Strategy 3: skip first row (bad header) + skip bad lines
            dict(encoding='utf-8-sig', sep=',', engine='python', on_bad_lines='skip', skiprows=1),
            # Strategy 4: try latin-1 encoding + skip bad lines
            dict(encoding='latin-1', sep=',', engine='python', on_bad_lines='skip'),
            # Strategy 5: auto-detect separator
            dict(encoding='utf-8-sig', sep=None, engine='python', on_bad_lines='skip'),
        ]
        last_error = None
        for strategy in read_strategies:
            try:
                tmp = pd.read_csv(file_path, **strategy)
                # Accept only if we have enough columns AND enough rows
                if len(tmp.columns) >= 4 and len(tmp) >= 5:
                    df = tmp
                    print(f'--- CSV read OK with strategy: {strategy} ({len(df)} rows, {len(df.columns)} cols) ---')
                    break
            except Exception as e:
                last_error = e
                continue
        if df is None:
            return {'error': f'Could not parse CSV file. Last error: {last_error}'}

    # Sanitize column names: strip whitespace and remove special characters
    # so LLMs can reference them without confusion (e.g. 'Close*' → 'Close')
    def _clean_col(name: str) -> str:
        name = name.strip()
        cleaned = re.sub(r'[^A-Za-z0-9_\s]', '', name).strip()
        cleaned = re.sub(r'\s+', '_', cleaned)
        return cleaned if cleaned else name

    df.columns = [_clean_col(c) for c in df.columns]
    # Drop any unnamed/empty columns
    df = df.loc[:, df.columns.str.len() > 0]
    profile = _profile(df)

    print(f'--- Profile: dates={profile["date"]}, cats={profile["cat"]}, nums={profile["num"]} ---')

    # ── 1. DASHBOARD MODE ──────────────────────────────────────────────────────
    if dashboard_intent:
        print('--- Dashboard mode ---')
        detailed = _is_detailed_query(query)
        print(f'--- Detailed query: {detailed} ---')

        if detailed:
            # DETAILED: parse query for column hints, fill gaps with auto-profile
            query_configs = _configs_from_query(query, df, profile)
            print(f'--- Query configs ({len(query_configs)}): {query_configs} ---')
        else:
            query_configs = []

        # Fill remaining slots with auto-profile
        if len(query_configs) < 4:
            auto = _auto_configs(df, profile)
            seen_keys = {(c['type'], tuple(c['columns'])) for c in query_configs}
            for ac in auto:
                key = (ac['type'], tuple(ac['columns']))
                if key not in seen_keys and len(query_configs) < 4:
                    query_configs.append(ac)

        final_configs = query_configs[:4]
        print(f'--- Final configs: {final_configs} ---')

        # Render all charts
        images = []
        for cfg in final_configs:
            url = _render_chart(df, cfg, temp_plot_dir)
            if url:
                images.append(url)

        # Emergency fallback: if some charts failed, try auto-profile replacements
        if len(images) < len(final_configs):
            print('--- Some charts failed, trying auto fallback ---')
            for ac in _auto_configs(df, profile):
                if len(images) >= 4:
                    break
                url = _render_chart(df, ac, temp_plot_dir)
                if url:
                    images.append(url)

        if not images:
            return {'error': 'Could not generate any charts for this file.'}

        n = len(images)
        mode_label = 'custom' if detailed else 'auto-detected'
        return {
            'answer': f'Generated {n}-chart dashboard ({mode_label} layout).',
            'dashboard_images': images,
        }

    # ── 2. SINGLE PLOT MODE ────────────────────────────────────────────────────
    elif plotting_intent:
        if any(kw in query.lower() for kw in ('forecast', 'predict', 'project')):
            return generate_forecast_plot(df, file_name, periods)

        # Find the most relevant column from query
        tokens = re.findall(r'[\w\-]+', query)
        bigrams = [f'{tokens[i]} {tokens[i+1]}' for i in range(len(tokens) - 1)]
        col_name = None
        for tok in bigrams + tokens:
            col_name = _resolve(tok, df.columns.tolist())
            if col_name:
                break

        if not col_name:
            col_name = (profile['cat'] or profile['num'] or [df.columns[0]])[0]

        value_col = profile['num'][0] if profile['num'] and col_name not in profile['num'] else None

        try:
            plt.figure(figsize=(10, 6))
            if chart_type == 'pie':
                _render_pie(df, col_name, value_col)
            else:
                _render_bar(df, col_name, value_col)
            path = _save_fig(temp_plot_dir, prefix='plot')
            return {'answer': f"Generated {chart_type} chart for '{col_name}'.", 'image_path': path}
        except Exception as e:
            plt.close()
            return {'error': f'Error generating chart: {e}'}

    # ── 3. TEXT / ANALYTICAL MODE ──────────────────────────────────────────────
    else:
        llm = ChatOllama(model='phi3:mini')

        # Pre-sort df by date column, then set date as index so LLM rolling ops
        # only touch numeric columns (avoids 'Cannot aggregate datetime' errors)
        date_cols = profile.get('date', [])
        df_sorted = df.copy()
        date_index_name = None
        if date_cols:
            try:
                dc = date_cols[0]
                df_sorted[dc] = pd.to_datetime(df_sorted[dc], errors='coerce')
                df_sorted = df_sorted.sort_values(dc).set_index(dc)
                df_sorted.index.name = dc
                date_index_name = dc
            except Exception:
                df_sorted = df.copy()

        prompt = f"""
Generate ONLY valid Python pandas code to answer the query.
DataFrame is named 'df'. Store the final answer in a variable called 'result'.
No imports, no markdown fences, no explanations — code only.

IMPORTANT RULES:
- df.index is the date column named '{date_index_name or "none"}' (datetime, sorted ascending oldest-first).
- For rolling/moving averages: use e.g. df['Close'].rolling(50).mean()
- NEVER use Series.join(). If you need to combine multiple metrics (like two moving averages),
  use pd.concat([ma50, ma200], axis=1) or create a new combined DataFrame.
- Drop NaN rows from the final result using .dropna() before storing it in 'result'.
- 'result' must be a DataFrame, Series, or scalar.

Column schema (date is the index):
{df_sorted.dtypes.to_string()}

Sample rows (oldest first):
{df_sorted.head(3).to_string()}

Query: "{query}"
"""
        def _json_safe(obj):
            """Recursively convert non-JSON-serializable types to safe representations."""
            import numpy as np
            if isinstance(obj, dict):
                return {str(k): _json_safe(v) for k, v in obj.items()}
            elif isinstance(obj, (list, tuple, np.ndarray, pd.Index, pd.Series)):
                return [_json_safe(i) for i in (obj.tolist() if hasattr(obj, 'tolist') else obj)]
            elif isinstance(obj, (pd.Timestamp, pd.DatetimeIndex, pd.Period)):
                return str(obj)
            elif isinstance(obj, (np.integer, int)):
                return int(obj)
            elif isinstance(obj, (np.floating, float)):
                return None if (pd.isna(obj) or np.isinf(obj)) else float(obj)
            elif pd.isna(obj) or obj is pd.NaT:
                return None
            elif isinstance(obj, (str, bool, type(None))):
                return obj
            return str(obj)

        try:
            code = llm.invoke(prompt).content.strip()
            code = re.sub(r'^```(?:python)?\n?|```$', '', code, flags=re.MULTILINE).strip()
            print(f'--- Generated code:\n{code}\n---')
            local_vars = {'df': df_sorted, 'pd': pd}
            exec(code, {}, local_vars)
            result = local_vars.get('result')

            if isinstance(result, (pd.DataFrame, pd.Series)):
                out = result.head(50)
                if isinstance(out, pd.Series):
                    out = out.to_frame()
                out = out.reset_index()
                return {'answer': _json_safe(out.to_dict(orient='records'))}
            else:
                return {'answer': _json_safe(result)}
        except Exception as e:
            return {'error': f'Error executing generated code: {e}'}
