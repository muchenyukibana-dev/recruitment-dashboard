import streamlit as st
import gspread
from oauth2client.service_account import ServiceAccountCredentials
import pandas as pd
import re
import time
import logging
from datetime import datetime
import unicodedata
import random

logger = logging.getLogger(__name__)

# ==========================================
# 🔧 配置区域
# ==========================================
SALES_SHEET_ID = '1jniQ-GpeMINjQMebniJ_J1eLVLQIR1NGbSjTtOFP9Q8'
SALES_TAB_NAME = 'Positions'
COMMISSION_SUMMARY_ID = '1A3K3RLlVNzCSCI-AkXAh8-K99gDSpCM7L9oNOCY0Obs'
COMMISSION_TAB_NAME = 'Commission Detail'

TEAM_CONFIG_TEMPLATE = [
    {
        "name": "Raul Solis",
        "id": "1vQuN-iNBRUug5J6gBMX-52jp6oogbA77SaeAf9j_zYs",
        "keyword": "Name",
        "base_salary": 11000
    },
    {
        "name": "Estela Peng",
        "id": "1sUkffAXzWnpzhhmklqBuwtoQylpR1U18zqBQ-lsp7Z4",
        "keyword": "姓名",
        "base_salary": 20800
    },
    {
        "name": "Ana Cruz",
        "id": "1VMVw5YCV12eI8I-VQSXEKg86J2IVZJEgjPJT7ggAFD0",
        "keyword": "Name",
        "base_salary": 13000
    },
    {
        "name": "Karina Albarran",
        "id": "1zc4ghvfjIxH0eJ2aXfopOWHqiyTDlD8yFNjBzpH07D8",
        "keyword": "Name",
        "base_salary": 15000
    },
]

QUARTERLY_INDIVIDUAL_GOAL = 87
QUARTERLY_GOAL_INTERN = 87
MONTHLY_GOAL = 116
QUARTERLY_TEAM_GOAL = 348

API_DELAY_BASE = 0.5      # 仅用于限流重试时的退避基数
API_DELAY_JITTER = 0.3
MAX_RETRIES = 5
CACHE_TTL = 600           # 缓存 10 分钟

# ==========================================

st.set_page_config(page_title="Fill The Pit", page_icon="🎮", layout="wide")

# --- 🎨 PLAYFUL CSS STYLING ---
st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Press+Start+2P&display=swap');
    @import url('https://fonts.googleapis.com/css2?family=Fredoka+One&display=swap');

    .stApp {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        font-family: 'Press Start 2P', monospace;
    }

    h1 {
        text-shadow: 4px 4px 0px #000000;
        color: #FFD700 !important;
        text-align: center;
        font-size: 3.5em !important;
        margin-bottom: 20px;
        -webkit-text-stroke: 2px #000;
    }

    .stButton {
        display: flex;
        justify-content: center;
        width: 100%;
    }
    .stButton>button {
        background-color: #FF4757;
        color: white;
        border: 4px solid #000;
        border-radius: 15px;
        font-family: 'Press Start 2P', monospace;
        font-size: 24px !important;
        padding: 20px 40px !important;
        box-shadow: 0px 8px 0px #a71c2a;
        transition: all 0.1s;
        width: 100%;
    }
    .stButton>button:hover {
        transform: translateY(4px);
        box-shadow: 0px 4px 0px #a71c2a;
        background-color: #ff6b81;
        color: #FFF;
        border-color: #000;
    }
    .stButton>button:active {
        transform: translateY(8px);
        box-shadow: 0px 0px 0px #a71c2a;
    }

    /* --- PROGRESS BARS --- */
    .pit-container {
        background-color: #eee;
        border: 3px solid #000;
        border-radius: 12px;
        width: 100%;
        position: relative;
        margin-bottom: 12px;
        box-shadow: 4px 4px 0px rgba(0,0,0,0.2);
        overflow: hidden;
    }

    .pit-height-std { height: 25px; }
    .pit-height-boss { height: 60px; border-width: 4px; }

    @keyframes barberpole {
        from { background-position: 0 0; }
        to { background-position: 50px 50px; }
    }

    @keyframes rainbow-move {
        0% { background-position: 0% 50%; }
        50% { background-position: 100% 50%; }
        100% { background-position: 0% 50%; }
    }

    .pit-fill-boss {
        background: linear-gradient(270deg, #ff6b6b, #feca57, #48dbfb, #ff9ff3, #54a0ff);
        background-size: 400% 400%;
        animation: rainbow-move 6s ease infinite;
        height: 100%;
        display: flex;
        align-items: center;
        justify-content: flex-end;
    }

    .pit-fill-season {
        background-image: linear-gradient(45deg, #3742fa 25%, #5352ed 25%, #5352ed 50%, #3742fa 50%, #3742fa 75%, #5352ed 75%, #5352ed 100%);
        background-size: 50px 50px;
        animation: barberpole 3s linear infinite;
        height: 100%;
        display: flex;
        align-items: center;
        justify-content: flex-end;
    }

    .money-fill {
        background-image: linear-gradient(45deg, #2ed573 25%, #7bed9f 25%, #7bed9f 50%, #2ed573 50%, #2ed573 75%, #7bed9f 75%, #7bed9f 100%);
        background-size: 50px 50px;
        animation: barberpole 4s linear infinite;
        height: 100%;
        display: flex;
        align-items: center;
        justify-content: flex-end;
    }

    .cv-fill {
        background-image: linear-gradient(45deg, #ff9ff3 25%, #f368e0 25%, #f368e0 50%, #ff9ff3 50%, #ff9ff3 75%, #f368e0 75%, #f368e0 100%);
        background-size: 50px 50px;
        animation: barberpole 3s linear infinite;
        height: 100%;
        display: flex;
        align-items: center;
        justify-content: flex-end;
    }

    .cat-squad {
        margin-right: 10px;
        font-size: 24px;
        filter: drop-shadow(2px 2px 0px rgba(0,0,0,0.5));
    }

    /* --- CARDS --- */
    .player-card {
        background-color: #FFFFFF;
        border: 4px solid #000;
        border-radius: 15px;
        padding: 20px;
        margin-bottom: 30px;
        color: #333;
        box-shadow: 8px 8px 0px rgba(0,0,0,0.2);
        transition: transform 0.2s;
    }
    .player-card:hover {
        transform: translateY(-2px);
    }

    .card-border-1 { border-bottom: 6px solid #ff6b6b; }
    .card-border-2 { border-bottom: 6px solid #feca57; }
    .card-border-3 { border-bottom: 6px solid #48dbfb; }
    .card-border-4 { border-bottom: 6px solid #ff9ff3; }

    .player-header {
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin-bottom: 15px;
        border-bottom: 2px dashed #ddd;
        padding-bottom: 10px;
    }
    .player-name {
        font-size: 1.1em;
        font-weight: bold;
        color: #2d3436;
    }

    .status-badge-pass {
        background-color: #2ed573;
        color: white;
        padding: 8px 12px;
        border-radius: 20px;
        border: 2px solid #000;
        font-size: 0.6em;
        box-shadow: 2px 2px 0px #000;
        animation: bounce 1s infinite alternate;
    }
    @keyframes bounce { from { transform: translateY(0); } to { transform: translateY(-2px); } }

    .sub-label {
        font-family: 'Fredoka One', sans-serif;
        font-size: 0.8em;
        color: #FFFFFF;
        margin-bottom: 5px;
        text-transform: uppercase;
        letter-spacing: 1px;
        text-shadow: 1px 1px 0px #000;
    }

    .comm-unlocked {
        background-color: #fff4e6;
        border: 2px solid #ff9f43;
        border-radius: 10px;
        color: #e67e22;
        text-align: center;
        padding: 10px;
        margin-top: 15px;
        font-weight: bold;
        font-size: 0.9em;
        box-shadow: inset 0 0 10px #ffeaa7;
    }
    .comm-locked {
        background-color: #f1f2f6;
        border: 2px solid #ced6e0;
        border-radius: 10px;
        color: #a4b0be;
        text-align: center;
        padding: 10px;
        margin-top: 15px;
        font-size: 0.8em;
    }

    .header-bordered {
        background-color: #FFFFFF;
        border: 4px solid #000;
        border-radius: 15px;
        box-shadow: 6px 6px 0px #000000;
        padding: 20px;
        text-align: center;
        margin-bottom: 25px;
        color: #2d3436;
        font-size: 1.2em;
    }

    .stat-card {
        background-color: #fff;
        border: 3px solid #000;
        border-radius: 10px;
        padding: 10px;
        text-align: center;
        box-shadow: 4px 4px 0px rgba(0,0,0,0.1);
    }
    .stat-val { color: #000; font-size: 1.2em; font-weight: bold; }
    .stat-name { color: #555; font-size: 0.8em; }

    .dataframe { font-family: 'Press Start 2P', monospace !important; font-size: 0.8em !important; }
    </style>
    """, unsafe_allow_html=True)


# ==========================================
# 🧮 工具函数
# ==========================================
def exponential_backoff(retry_count):
    delay = (2 ** retry_count) * API_DELAY_BASE + random.uniform(0, API_DELAY_JITTER)
    return min(delay, 10)


def safe_google_api_call(func, *args, **kwargs):
    """成功时不再 sleep；只有遇到限流(429/quota)才退避重试。
    其他错误记录到日志并返回 None（不在缓存函数内调用 st.*）。"""
    last_err = None
    for retry in range(MAX_RETRIES):
        try:
            return func(*args, **kwargs)
        except Exception as e:
            last_err = e
            msg = str(e).lower()
            if "429" in msg or "quota" in msg or "rate limit" in msg:
                time.sleep(exponential_backoff(retry))
                continue
            logger.warning("Google API 调用失败: %s", e)
            return None
    logger.warning("达到最大重试次数: %s", last_err)
    return None


def normalize_text(text):
    if pd.isna(text):
        return ""
    return ''.join(c for c in unicodedata.normalize('NFD', str(text))
                   if unicodedata.category(c) != 'Mn').lower()


def calculate_commission_tier(total_gp, base_salary, is_team_lead=False):
    if is_team_lead:
        t1, t2, t3 = 4.5, 6.75, 11.25
    else:
        t1, t2, t3 = 9.0, 13.5, 22.5
    if total_gp < t1 * base_salary:
        return 0, 0
    elif total_gp < t2 * base_salary:
        return 1, 1
    elif total_gp < t3 * base_salary:
        return 2, 2
    else:
        return 3, 3


def is_qualified_by_quarter(role, cv_qtr, gp_qtr, base_salary, is_team_lead):
    is_intern = (role == "Intern")
    if is_intern:
        return cv_qtr >= QUARTERLY_GOAL_INTERN
    target_multi = 4.5 if is_team_lead else 9.0
    fin_target = base_salary * target_multi
    return (gp_qtr >= fin_target) or (cv_qtr >= QUARTERLY_INDIVIDUAL_GOAL)


# ==========================================
# 🔗 Google 连接（资源级缓存，只连一次）
# ==========================================
@st.cache_resource(show_spinner=False)
def connect_to_google():
    scope = ["https://spreadsheets.google.com/feeds", "https://www.googleapis.com/auth/drive"]
    try:
        if "gcp_service_account" in st.secrets:
            creds_dict = dict(st.secrets["gcp_service_account"])
            creds = ServiceAccountCredentials.from_json_keyfile_dict(creds_dict, scope)
            return gspread.authorize(creds)
        return None
    except Exception as e:
        logger.warning("连接失败: %s", e)
        return None


def get_quarter_info():
    today = datetime.now()
    y = today.year
    m = today.month
    q = (m - 1) // 3 + 1
    s = (q - 1) * 3 + 1
    e = s + 2
    qtr_tabs = [f"{y}{mm:02d}" for mm in range(s, e + 1)]
    return qtr_tabs, q, s, e, y


# ==========================================
# 📥 数据读取（全部带缓存）
# ==========================================
def _parse_role(ws):
    rng = safe_google_api_call(ws.range, "A1:B1")
    if not rng or len(rng) < 2:
        return "Full-Time", False, "Consultant"
    a1 = rng[0].value.strip().lower()
    b1 = rng[1].value.strip()
    title = b1 if "title" in a1 and b1 else "Consultant"
    is_intern = "intern" in title.lower()
    is_lead = "team lead" in title.lower() or "manager" in title.lower()
    role = "Intern" if is_intern else "Full-Time"
    return role, is_lead, title.title()


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def load_team(_client, team_cfg):
    """读取每个人的角色。每人只 open 一次表格。"""
    team = []
    for cfg in team_cfg:
        role, lead, title = "Full-Time", False, "Consultant"
        sheet = safe_google_api_call(_client.open_by_key, cfg["id"])
        if sheet:
            ws = safe_google_api_call(sheet.worksheet, "Credentials")
            if ws is None:
                ws = safe_google_api_call(sheet.get_worksheet, 0)
            if ws is not None:
                role, lead, title = _parse_role(ws)
        team.append({**cfg, "role": role, "is_team_lead": lead, "title": title})
    return team


def parse_cv_rows(rows, cfg, month_tab):
    key = cfg.get("keyword", "Name")
    comp = ["Company", "Client", "Cliente", "公司名称", "客户"]
    pos = ["Position", "Role", "Posición", "职位", "岗位"]
    cnt, det = 0, []
    curr_c = curr_p = "Unknown"
    for r in rows:
        if not r:
            continue
        cl = [str(x).strip() for x in r]
        if key in cl:
            i = cl.index(key)
            cs = [x for x in cl[i + 1:] if x]
            cnt += len(cs)
            det += [{"Consultant": cfg["name"], "Company": curr_c,
                     "Position": curr_p, "Month": month_tab, "Count": 1} for _ in cs]
        elif cl and cl[0] in comp:
            curr_c = cl[1] if len(cl) > 1 else "Unknown"
        elif cl and cl[0] in pos:
            curr_p = cl[1] if len(cl) > 1 else "Unknown"
    return cnt, det


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def load_cv_data(_client, team_cfg, qtr_tabs, curr_mm):
    """只读本季度的月份 tab；每人只 open 一次表格。"""
    monthly, qtr, details, errors = {}, {}, [], []
    for cfg in team_cfg:
        name = cfg["name"]
        monthly[name], qtr[name] = 0, 0
        sheet = safe_google_api_call(_client.open_by_key, cfg["id"])
        if not sheet:
            errors.append(f"无法打开 {name} 的表格")
            continue
        worksheets = safe_google_api_call(sheet.worksheets) or []
        titles = {w.title: w for w in worksheets}
        for m in qtr_tabs:
            if m not in titles:
                continue
            rows = safe_google_api_call(titles[m].get_all_values)
            if rows is None:
                errors.append(f"读取 {name} 的 {m} 失败")
                continue
            cnt, det = parse_cv_rows(rows, cfg, m)
            details += det
            qtr[name] += cnt
            if m == curr_mm:
                monthly[name] = cnt
    return monthly, qtr, details, errors


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def fetch_financial_df(_client, team_names, year, s, e):
    try:
        sheet = safe_google_api_call(_client.open_by_key, SALES_SHEET_ID)
        if not sheet:
            return pd.DataFrame()
        ws = safe_google_api_call(sheet.worksheet, SALES_TAB_NAME)
        if ws is None:
            ws = safe_google_api_call(sheet.get_worksheet, 0)
        if ws is None:
            return pd.DataFrame()
        rows = safe_google_api_call(ws.get_all_values)
        if not rows:
            return pd.DataFrame()

        cc, co, cp, cs, cpt = -1, -1, -1, -1, -1
        found = False
        rec = []
        for r in rows:
            if not any(c.strip() for c in r):
                continue
            rl = [str(x).strip().lower() for x in r]
            if not found:
                if any("linkeazi" in c for c in rl) and any("onboarding" in c for c in rl):
                    for i, c in enumerate(rl):
                        if "linkeazi" in c and "consultant" in c: cc = i
                        if "onboarding" in c and "date" in c: co = i
                        if "candidate" in c and "salary" in c: cs = i
                        if "payment" in c and "onboard" not in c: cp = i
                        if "percentage" in c or "pct" in c or c == "%": cpt = i
                    found = True
                    continue
            else:
                if min(cc, co, cs) < 0:
                    return pd.DataFrame()
                ru = " ".join(rl).upper()
                if "POSITION" in ru and "PLACED" not in ru:
                    break
                if len(r) <= max(cc, co, cs):
                    continue
                name = r[cc].strip()
                if not name:
                    continue
                od_str = r[co].strip()
                od = None
                for f in ["%Y-%m-%d", "%d/%m/%Y", "%Y/%m/%d", "%m/%d/%Y", "%d-%b-%y"]:
                    try:
                        od = datetime.strptime(od_str, f)
                        break
                    except Exception:
                        pass
                if not od:
                    continue
                if not (od.year == year and s <= od.month <= e):
                    continue
                match = "Unknown"
                n_norm = normalize_text(name)
                for t_name in team_names:
                    t_norm = normalize_text(t_name)
                    if t_norm in n_norm or n_norm in t_norm:
                        match = t_name
                        break
                if match == "Unknown":
                    continue
                sal_raw = str(r[cs]).replace(',', '').replace('$', '').replace('MXN', '').strip()
                try:
                    sal = float(sal_raw)
                except Exception:
                    sal = 0
                pct = 1.0
                if cpt != -1 and len(r) > cpt:
                    ps = str(r[cpt]).replace('%', '').strip()
                    try:
                        pf = float(ps)
                        pct = pf / 100 if pf > 1 else pf
                    except Exception:
                        pct = 1.0
                factor = 1.0 if sal < 20000 else 1.5
                gp = sal * factor * pct
                pay_str = r[cp].strip() if (cp != -1 and len(r) > cp) else ""
                stat = "Paid" if len(pay_str) > 5 else "Pending"
                rec.append({
                    "Consultant": match,
                    "GP": gp,
                    "Candidate Salary": sal,
                    "Percentage": pct,
                    "Onboard Date": od,
                    "Payment Date": pay_str,
                    "Status": stat
                })
        return pd.DataFrame(rec)
    except Exception as ex:
        logger.warning("读取财务数据失败: %s", ex)
        return pd.DataFrame()


@st.cache_data(ttl=CACHE_TTL, show_spinner=False)
def load_commission_df(_client):
    """整张佣金表只读一次。"""
    sheet = safe_google_api_call(_client.open_by_key, COMMISSION_SUMMARY_ID)
    if not sheet:
        return pd.DataFrame()
    ws = safe_google_api_call(sheet.worksheet, COMMISSION_TAB_NAME)
    if ws is None:
        return pd.DataFrame()
    data = safe_google_api_call(ws.get_all_records)
    if not data:
        return pd.DataFrame()
    df = pd.DataFrame(data)
    if "Consultant" not in df.columns:
        return pd.DataFrame()
    df["name_norm"] = df["Consultant"].apply(normalize_text)
    if "Month" in df.columns:
        df["Month"] = pd.to_datetime(df["Month"], errors="coerce")
    return df


def lookup_commission(df_comm, consultant_name):
    if df_comm is None or df_comm.empty:
        return 0.0
    n_norm = normalize_text(consultant_name)
    match_row = df_comm[(df_comm["name_norm"] == n_norm) |
                        (df_comm["name_norm"].str.contains(n_norm, regex=False))].copy()
    if match_row.empty or "Final_Commission" not in match_row.columns:
        return 0.0
    if "Month" in match_row.columns and match_row["Month"].notna().any():
        latest = match_row["Month"].max()
        match_row = match_row[match_row["Month"] == latest]
    return float(pd.to_numeric(match_row["Final_Commission"], errors="coerce").sum())


# ==========================================
# 🎨 UI 渲染函数
# ==========================================
def bar_html(cur, goal, cls, lbl, boss=False):
    pct = (cur / goal) * 100 if goal > 0 else 0
    dp = min(pct, 100)
    h = "pit-height-boss" if boss else "pit-height-std"
    cat = "🎉" if pct >= 100 else ""
    return f"""
    <div style="margin-bottom:5px;">
        <div class="sub-label">{lbl} ({pct:.1f}%)</div>
        <div class="pit-container {h}">
            <div class="{cls}" style="width:{dp}%; height:100%;">
                <div class="cat-squad">{cat}</div>
            </div>
        </div>
    </div>
    """


def render_card(conf, qcv, gp_actual, gp_target, comm, level, idx):
    """整张卡片拼成一个 HTML 字符串，一次输出，避免 div 被 Streamlit 拆开。"""
    name = conf["name"]
    is_lead = conf.get("is_team_lead", False)
    is_intern = (conf["role"] == "Intern")
    crown = "👑" if is_lead else ""
    border = f"card-border-{(idx % 4) + 1}"
    level_text = f"LEVEL {level}"

    parts = [f"""
    <div class="player-card {border}">
        <div class="player-header">
            <div class="player-name">{name} {crown}</div>
            <div class="status-badge-pass">{level_text}</div>
        </div>
    """]

    parts.append(bar_html(qcv, QUARTERLY_GOAL_INTERN if is_intern else QUARTERLY_INDIVIDUAL_GOAL,
                          "cv-fill", "Q. CVs"))

    if not is_intern:
        parts.append(bar_html(gp_actual, gp_target, "money-fill", "GP TARGET"))

    if is_intern:
        parts.append('<div class="comm-locked">INTERNSHIP TRACK</div>')
    elif comm > 0:
        parts.append(f'<div class="comm-unlocked">💰 UNLOCKED: ${comm:,.2f}</div>')
    else:
        parts.append('<div class="comm-locked">🔒 LOCKED</div>')

    parts.append("</div>")
    st.markdown("".join(parts), unsafe_allow_html=True)


# ==========================================
# 🚀 主程序
# ==========================================
def main():
    qtr_tabs, q_num, s_m, e_m, year = get_quarter_info()
    curr_mm = datetime.now().strftime("%Y%m")

    st.title("👾 FILL THE PIT 👾")

    # 按钮居中：用三列，按钮放中间
    _, mid, _ = st.columns([1, 2, 1])
    with mid:
        if st.button("🚩 PRESS START"):
            st.session_state["started"] = True

    if not st.session_state.get("started"):
        return

    with st.sidebar:
        if st.button("🔄 刷新数据（清除缓存）"):
            st.cache_data.clear()
            st.rerun()

    client = connect_to_google()
    if not client:
        st.error("未配置 GCP 密钥或连接失败，请检查 st.secrets['gcp_service_account']")
        return

    t0 = time.time()

    with st.spinner("🔐 LOADING TEAM..."):
        team = load_team(client, TEAM_CONFIG_TEMPLATE)

    with st.spinner("📥 读取简历数据..."):
        monthly_cv, qtr_cv, all_details, cv_errors = load_cv_data(
            client, TEAM_CONFIG_TEMPLATE, qtr_tabs, curr_mm)

    with st.spinner("💰 读取财务与佣金数据..."):
        team_names = tuple(t["name"] for t in team)
        df_sales = fetch_financial_df(client, team_names, year, s_m, e_m)
        df_comm = load_commission_df(client)

    st.caption(f"数据读取耗时 {time.time() - t0:.1f}s（10 分钟内重复点击会走缓存）")

    if cv_errors:
        with st.expander("⚠️ 部分数据读取失败", expanded=True):
            for err in cv_errors:
                st.write(f"- {err}")

    # ---------- 月度团队目标 ----------
    mt = sum(monthly_cv.values())
    st.markdown(f'<div class="header-bordered" style="border-color:#feca57;">🏆 TEAM MONTHLY GOAL ({curr_mm})</div>',
                unsafe_allow_html=True)
    ph_m = st.empty()
    ph_ms = st.empty()
    steps = 15
    for step in range(steps + 1):
        v = (mt / steps) * step
        ph_m.markdown(f"""
        <div class="sub-label" style="font-size:1.2em;text-align:center;">{int(v)} / {MONTHLY_GOAL} CVs</div>
        <div class="pit-container pit-height-boss">
            <div class="pit-fill-boss" style="width:{min((v / MONTHLY_GOAL) * 100, 100)}%;">
                <div class="cat-squad" style="font-size:40px;">🔥</div>
            </div>
        </div>
        """, unsafe_allow_html=True)
        if step == steps:
            cols = ph_ms.columns(len(team))
            for i, p in enumerate(team):
                with cols[i]:
                    st.markdown(
                        f"""<div class="stat-card"><div class="stat-name">{p['name']}</div><div class="stat-val">{monthly_cv[p['name']]}</div></div>""",
                        unsafe_allow_html=True)
        time.sleep(0.01)
    if mt >= MONTHLY_GOAL:
        st.balloons()
        time.sleep(1)

    # ---------- 季度团队目标 ----------
    qt = sum(qtr_cv.values())
    st.markdown(
        f'<div class="header-bordered" style="border-color:#54a0ff;margin-top:20px;">🌊 TEAM QUARTERLY GOAL (Q{q_num})</div>',
        unsafe_allow_html=True)
    ph_q = st.empty()
    for step in range(steps + 1):
        v = (qt / steps) * step
        ph_q.markdown(f"""
        <div class="sub-label" style="font-size:1.2em;text-align:center;">{int(v)} / {QUARTERLY_TEAM_GOAL} CVs</div>
        <div class="pit-container pit-height-boss">
            <div class="pit-fill-season" style="width:{min((v / QUARTERLY_TEAM_GOAL) * 100, 100)}%;">
                <div class="cat-squad" style="font-size:40px;">🌊</div>
            </div>
        </div>
        """, unsafe_allow_html=True)
        time.sleep(0.01)

    # ---------- 个人卡片 ----------
    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown(f'<div class="header-bordered" style="border-color:#48dbfb;">❄️ PLAYER STATS (Q{q_num})</div>',
                unsafe_allow_html=True)
    cols = st.columns(2) + st.columns(2)

    for i, p in enumerate(team):
        name = p["name"]
        qcv = qtr_cv.get(name, 0)
        base_salary = p["base_salary"]
        is_lead = p["is_team_lead"]
        is_intern = (p["role"] == "Intern")

        if not df_sales.empty:
            gp_actual = df_sales[df_sales["Consultant"] == name]["GP"].sum()
        else:
            gp_actual = 0
        gp_target = base_salary * (4.5 if is_lead else 9.0)
        level, _ = calculate_commission_tier(gp_actual, base_salary, is_lead)
        comm = 0.0 if is_intern else lookup_commission(df_comm, name)

        with cols[i]:
            render_card(p, qcv, gp_actual, gp_target, comm, level, i)

    # ---------- 日志 ----------
    if all_details:
        st.markdown("---")
        df = pd.DataFrame(all_details)
        with st.expander(f"📜 MISSION LOGS ({curr_mm})", expanded=False):
            dfm = df[df["Month"] == curr_mm]
            tabs = st.tabs([x["name"] for x in team])
            for i, t in enumerate(tabs):
                with t:
                    sub = dfm[dfm["Consultant"] == team[i]["name"]]
                    if sub.empty:
                        st.info("NO DATA")
                    else:
                        agg = (sub.groupby(["Company", "Position"])["Count"].sum()
                               .reset_index().sort_values("Count", ascending=False))
                        agg["Count"] = agg["Count"].astype(str)
                        st.dataframe(agg, use_container_width=True, hide_index=True)
        with st.expander("📊 CV SUMMARY (本季度)", expanded=False):
            agg = (df.groupby(["Company", "Position"])["Count"].sum()
                   .reset_index().sort_values("Count", ascending=False))
            agg.columns = ["CLIENT", "ROLE", "TOTAL CVs"]
            st.dataframe(agg, use_container_width=True, hide_index=True)


if __name__ == "__main__":
    main()
