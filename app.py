from __future__ import annotations

import html
from datetime import date, datetime, timedelta
from typing import Any

import pandas as pd
import streamlit as st

from database import (
    add_receipts,
    build_engine,
    cancel_order,
    create_direct_order,
    database_mode,
    export_database_xlsx,
    get_activity_log,
    get_direct_products,
    get_global_search,
    get_order_channels,
    get_order_lines,
    get_order_sources,
    get_receipts_for_order,
    get_recent_receipts,
    get_vendors,
    initialize_database,
    summarize_orders,
    upsert_order_source,
    upsert_product,
    upsert_vendor,
)


st.set_page_config(
    page_title="옵티마 주문관리",
    page_icon="📦",
    layout="wide",
    initial_sidebar_state="expanded",
)


CUSTOM_CSS = """
<style>
:root { --primary:#234A3A; --soft:#F5F7F5; --border:#E4E8E5; --danger:#B42318; }
[data-testid="stAppViewContainer"] { background:#FBFCFB; }
.block-container { padding-top:1.2rem; padding-bottom:3rem; max-width:1450px; }
[data-testid="stSidebar"] { background:#F4F7F5; border-right:1px solid var(--border); }
h1, h2, h3 { letter-spacing:-0.03em; }
.small-muted { color:#66736D; font-size:.88rem; }
.section-note { padding:.75rem 1rem; background:#F0F5F2; border:1px solid #DCE8E1; border-radius:12px; }
.order-card { background:white; border:1px solid var(--border); border-radius:16px; padding:1rem 1.1rem; margin:.45rem 0; box-shadow:0 1px 2px rgba(20,42,32,.04); }
.card-title { font-size:1.05rem; font-weight:750; color:#19382C; }
.card-meta { color:#647169; font-size:.88rem; margin-top:.2rem; }
.chip { display:inline-block; padding:.18rem .52rem; border-radius:999px; font-size:.78rem; font-weight:700; margin-right:.25rem; }
.chip-pending { background:#FFF4CC; color:#7A5600; }
.chip-partial { background:#E8F1FF; color:#174EA6; }
.chip-complete { background:#E6F5EC; color:#1A6338; }
.chip-excess { background:#FDECEC; color:#A12622; }
.chip-cancel { background:#ECECEC; color:#555; }
.search-count { font-size:.9rem; color:#59655F; margin:.2rem 0 .7rem; }
@media (max-width: 700px) {
  .block-container { padding-left:.7rem; padding-right:.7rem; }
  [data-testid="stMetric"] { padding:.55rem; }
}
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


def secret_value(key: str, default: str = "") -> str:
    try:
        return str(st.secrets.get(key, default))
    except Exception:
        return default


@st.cache_resource
def get_engine():
    engine = build_engine(secret_value("database_url") or None)
    initialize_database(engine)
    return engine


engine = get_engine()


def authenticate() -> None:
    app_password = secret_value("app_password")
    admin_password = secret_value("admin_password")

    if "authenticated" not in st.session_state:
        st.session_state.authenticated = not bool(app_password or admin_password)
        st.session_state.role = "관리자" if st.session_state.authenticated else ""
        st.session_state.actor = "로컬 사용자" if st.session_state.authenticated else ""

    if st.session_state.authenticated:
        return

    st.title("📦 옵티마 주문관리")
    st.caption("직원용 주문·입고 관리 시스템")
    with st.form("login_form"):
        actor = st.text_input("이름", placeholder="예: 정희선")
        password = st.text_input("접속 비밀번호", type="password")
        submitted = st.form_submit_button("로그인", use_container_width=True, type="primary")
    if submitted:
        if admin_password and password == admin_password:
            st.session_state.authenticated = True
            st.session_state.role = "관리자"
            st.session_state.actor = actor.strip() or "관리자"
            st.rerun()
        elif app_password and password == app_password:
            st.session_state.authenticated = True
            st.session_state.role = "직원"
            st.session_state.actor = actor.strip() or "직원"
            st.rerun()
        else:
            st.error("비밀번호가 맞지 않습니다.")
    st.stop()


authenticate()


def is_admin() -> bool:
    return st.session_state.get("role") == "관리자"


def actor() -> str:
    return st.session_state.get("actor", "직원")


def safe(value: Any) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    return html.escape(str(value))


def money(value: Any) -> str:
    if value is None or pd.isna(value):
        return "-"
    return f"{int(value):,}원"


def date_text(value: Any) -> str:
    if value is None or pd.isna(value) or value == "":
        return "날짜 미입력"
    if isinstance(value, datetime):
        value = value.date()
    return str(value)


def status_chip(status: str) -> str:
    cls = {
        "미입고": "chip-pending",
        "부분입고": "chip-partial",
        "완료": "chip-complete",
        "초과입고": "chip-excess",
        "취소": "chip-cancel",
    }.get(status, "chip-pending")
    return f'<span class="chip {cls}">{safe(status)}</span>'


def order_card(row: pd.Series) -> None:
    st.markdown(
        f"""
        <div class="order-card">
          <div class="card-title">{safe(row['vendor_name'])} · {safe(row['order_code'])}</div>
          <div class="card-meta">거래일 {safe(date_text(row['transaction_date']))} · 카톡방 {safe(row.get('chat_name','') or '-')} · {int(row['item_count'])}개 품목</div>
          <div style="margin-top:.55rem">{status_chip(str(row['order_status']))}
          <span class="small-muted">주문 {int(row['ordered_qty']):,} / 입고 {int(row['received_qty']):,} / 차이 {int(row['remaining_qty']):,}</span></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def display_order_items(lines: pd.DataFrame) -> None:
    show = lines[["product_name", "unit_price", "ordered_qty", "received_qty", "remaining_qty", "item_status"]].copy()
    show.columns = ["제품", "단가", "주문", "누적 입고", "남은/초과", "상태"]
    show["단가"] = show["단가"].apply(lambda x: int(x) if pd.notna(x) else None)
    st.dataframe(
        show,
        hide_index=True,
        use_container_width=True,
        column_config={
            "단가": st.column_config.NumberColumn(format="%d원"),
            "주문": st.column_config.NumberColumn(format="%d개"),
            "누적 입고": st.column_config.NumberColumn(format="%d개"),
            "남은/초과": st.column_config.NumberColumn(format="%d개"),
        },
    )


def switch_page(page: str) -> None:
    st.session_state.page = page
    st.rerun()


PAGES = [
    "🏠 홈",
    "🔎 통합 검색",
    "🛒 일반 주문",
    "📥 직거래 입고대기",
    "⚠️ 수량 불일치",
    "✅ 완료 내역",
    "➕ 직거래 주문 추가",
    "🗂️ 업체·제품 관리",
    "💾 백업·설정",
]

with st.sidebar:
    st.markdown("## 📦 옵티마 주문관리")
    st.caption(f"{actor()} · {st.session_state.role}")
    sidebar_search = st.text_input("빠른 통합 검색", placeholder="제품, 업체, 카톡방, 주문번호")
    if st.button("검색", use_container_width=True):
        st.session_state.global_query = sidebar_search
        st.session_state.page = "🔎 통합 검색"
        st.rerun()
    page = st.radio("메뉴", PAGES, key="page", label_visibility="collapsed")
    st.divider()
    st.caption(database_mode(engine))
    if st.button("로그아웃", use_container_width=True):
        st.session_state.clear()
        st.rerun()


@st.cache_data(ttl=20)
def cached_order_lines(search: str = "", include_cancelled: bool = False) -> pd.DataFrame:
    return get_order_lines(engine, search=search, include_cancelled=include_cancelled)


def clear_data_cache() -> None:
    st.cache_data.clear()


def render_home() -> None:
    st.title("오늘 확인할 주문")
    st.caption("미입고와 부분 입고를 오래된 거래일부터 확인하세요.")

    lines = cached_order_lines()
    summary = summarize_orders(lines)
    pending = summary[summary["order_status"] == "미입고"]
    partial = summary[summary["order_status"] == "부분입고"]
    excess = summary[summary["order_status"] == "초과입고"]
    complete = summary[summary["order_status"] == "완료"]
    today = date.today()
    complete_today = complete[complete["last_received_date"] == today] if not complete.empty else complete

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("미입고 주문", len(pending))
    c2.metric("부분 입고", len(partial))
    c3.metric("수량 확인 필요", len(excess) + len(partial))
    c4.metric("오늘 완료", len(complete_today))

    q = st.text_input("홈에서 바로 검색", placeholder="제품명, 업체명, 카톡방, 주문번호")
    if q.strip():
        filtered = summarize_orders(cached_order_lines(q))
        st.subheader(f"검색 결과 {len(filtered)}건")
        for _, row in filtered.head(30).iterrows():
            order_card(row)
        return

    left, right = st.columns([1.45, 1])
    with left:
        st.subheader("오래된 입고대기")
        open_orders = summary[summary["order_status"].isin(["미입고", "부분입고"])].head(10)
        if open_orders.empty:
            st.success("현재 입고대기 주문이 없습니다.")
        else:
            for _, row in open_orders.iterrows():
                order_card(row)
        if st.button("입고대기 전체 보기", use_container_width=True):
            switch_page("📥 직거래 입고대기")
    with right:
        st.subheader("최근 입고 기록")
        recent = get_recent_receipts(engine, 10)
        if recent.empty:
            st.info("입고 기록이 없습니다.")
        else:
            recent_show = recent[["received_date", "vendor_name", "product_name", "received_qty", "checked_by"]].copy()
            recent_show.columns = ["입고일", "업체", "제품", "수량", "확인자"]
            st.dataframe(recent_show, hide_index=True, use_container_width=True)
        if st.button("새 직거래 주문 등록", use_container_width=True, type="primary"):
            switch_page("➕ 직거래 주문 추가")


def render_global_search() -> None:
    st.title("통합 검색")
    st.caption("일반 주문처, 직거래 제품·업체, 주문·입고 기록을 한 번에 검색합니다.")
    query = st.text_input(
        "검색어",
        value=st.session_state.get("global_query", ""),
        placeholder="예: 마그네슘 / 동국 / 강남동국 / IMP-0001",
    )
    st.session_state.global_query = query
    if not query.strip():
        st.info("제품명, 브랜드, 업체, 카톡방 또는 주문번호를 입력하세요.")
        return
    results = get_global_search(engine, query)
    tabs = st.tabs([
        f"일반 주문처 {len(results['order_sources'])}",
        f"직거래 제품 {len(results['direct_products'])}",
        f"주문 기록 {len(results['orders'])}",
    ])
    with tabs[0]:
        render_order_source_results(results["order_sources"])
    with tabs[1]:
        df = results["direct_products"]
        if df.empty:
            st.info("검색 결과가 없습니다.")
        else:
            show = df[["vendor_name", "chat_name", "product_name", "default_price", "active"]].copy()
            show.columns = ["업체", "카톡방", "제품", "기본 단가", "사용"]
            st.dataframe(show, hide_index=True, use_container_width=True)
    with tabs[2]:
        if results["orders"].empty:
            st.info("검색 결과가 없습니다.")
        else:
            for _, row in results["orders"].head(50).iterrows():
                order_card(row)


def render_order_source_results(df: pd.DataFrame) -> None:
    if df.empty:
        st.info("검색 결과가 없습니다.")
        return
    st.markdown(f'<div class="search-count">{len(df)}건</div>', unsafe_allow_html=True)
    for _, row in df.head(200).iterrows():
        with st.container(border=True):
            c1, c2 = st.columns([3, 1])
            with c1:
                st.markdown(f"**{row['product_or_brand']}**")
                st.caption(f"주문 방법: {row['order_channel']}" + (f" · {row['notes']}" if row["notes"] else ""))
            with c2:
                if str(row["url"]).strip():
                    st.link_button(f"{row['order_channel']} 열기", str(row["url"]), use_container_width=True)
                else:
                    st.info("사이트 링크 없음")


def render_general_orders() -> None:
    st.title("일반 주문")
    st.caption("브랜드 또는 제품을 검색하고 주문사이트로 바로 이동하세요.")
    c1, c2 = st.columns([3, 1])
    with c1:
        search = st.text_input("브랜드·제품 검색", placeholder="제품명 또는 브랜드명을 입력")
    with c2:
        channel = st.selectbox("주문 방법", ["전체"] + get_order_channels(engine))
    df = get_order_sources(engine, search=search, channel=channel)
    render_order_source_results(df)


def render_receiving() -> None:
    st.title("직거래 입고대기")
    st.caption("거래날짜가 오래된 순서입니다. 실제 들어온 수량을 기록하면 상태가 자동 계산됩니다.")
    c1, c2 = st.columns([3, 1])
    with c1:
        search = st.text_input("입고대기 검색", placeholder="제품, 업체, 카톡방, 주문번호")
    with c2:
        status_filter = st.selectbox("상태", ["전체", "미입고", "부분입고"])

    lines = cached_order_lines(search)
    summary = summarize_orders(lines)
    summary = summary[summary["order_status"].isin(["미입고", "부분입고"])]
    if status_filter != "전체":
        summary = summary[summary["order_status"] == status_filter]
    if summary.empty:
        st.success("조건에 맞는 입고대기 주문이 없습니다.")
        return

    for _, order in summary.iterrows():
        order_lines = lines[lines["order_id"] == order["order_id"]].copy()
        label = f"{date_text(order['transaction_date'])} · {order['vendor_name']} · {order['order_code']} · {order['order_status']}"
        with st.expander(label, expanded=False):
            st.caption(f"카톡방: {order['chat_name'] or '-'} · 주문자: {order['ordered_by'] or '-'}")
            if order["notes"]:
                st.info(str(order["notes"]))
            display_order_items(order_lines)
            st.markdown("#### 입고 수량 기록")
            form_key = f"receipt_{int(order['order_id'])}"
            with st.form(form_key):
                full_remaining = st.checkbox("모든 제품의 남은 수량을 전량 입고 처리")
                quantities: dict[int, int] = {}
                for _, item in order_lines.iterrows():
                    remaining = max(int(item["remaining_qty"]), 0)
                    col_a, col_b = st.columns([3, 1])
                    col_a.markdown(
                        f"**{item['product_name']}**  \n주문 {int(item['ordered_qty'])} · 누적 {int(item['received_qty'])} · 남음 {remaining}"
                    )
                    quantities[int(item["item_id"])] = col_b.number_input(
                        "이번 입고",
                        min_value=0,
                        step=1,
                        value=0,
                        key=f"qty_{int(order['order_id'])}_{int(item['item_id'])}",
                        label_visibility="visible",
                    )
                c1, c2 = st.columns(2)
                received_date = c1.date_input("입고일", value=date.today(), key=f"recv_date_{order['order_id']}")
                checked_by = c2.text_input("확인 직원", value=actor(), key=f"checker_{order['order_id']}")
                supplier = st.text_input("실제 입고 제약사·업체", placeholder="필요한 경우 입력", key=f"supplier_{order['order_id']}")
                note = st.text_area("입고 메모", placeholder="파손, 오배송, 분할 입고 등", key=f"receipt_note_{order['order_id']}")
                allow_excess = st.checkbox("주문 잔량보다 많이 들어온 경우에도 초과 입고로 기록")
                submitted = st.form_submit_button("입고 기록 저장", type="primary", use_container_width=True)
            if submitted:
                if full_remaining:
                    quantities = {
                        int(item["item_id"]): max(int(item["remaining_qty"]), 0)
                        for _, item in order_lines.iterrows()
                    }
                remaining_by_item = {int(item["item_id"]): max(int(item["remaining_qty"]), 0) for _, item in order_lines.iterrows()}
                excess_entries = [item_id for item_id, qty in quantities.items() if int(qty) > remaining_by_item.get(int(item_id), 0)]
                if excess_entries and not allow_excess:
                    st.error("입력 수량이 남은 주문수량보다 많습니다. 실제 초과 입고가 맞다면 확인란을 체크하세요.")
                else:
                    try:
                        count = add_receipts(
                            engine,
                            quantities=quantities,
                            received_date=received_date,
                            supplier=supplier,
                            checked_by=checked_by,
                            note=note,
                            actor=actor(),
                        )
                        clear_data_cache()
                        st.success(f"{count}개 품목의 입고 기록을 저장했습니다.")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))

            history = get_receipts_for_order(engine, int(order["order_id"]))
            if not history.empty:
                with st.popover("기존 입고 기록 보기"):
                    st.dataframe(history, hide_index=True, use_container_width=True)

            if is_admin():
                with st.popover("관리자 주문 취소"):
                    reason = st.text_input("취소 사유", key=f"cancel_reason_{order['order_id']}")
                    if st.button("이 주문 취소", key=f"cancel_{order['order_id']}", type="secondary"):
                        if not reason.strip():
                            st.error("취소 사유를 입력하세요.")
                        else:
                            cancel_order(engine, int(order["order_id"]), actor(), reason)
                            clear_data_cache()
                            st.rerun()


def render_discrepancies() -> None:
    st.title("수량 불일치")
    st.caption("주문수량과 누적 입고수량이 다른 건만 모았습니다.")
    search = st.text_input("불일치 검색", placeholder="제품, 업체, 카톡방, 주문번호")
    lines = cached_order_lines(search)
    mismatch = lines[lines["item_status"].isin(["부분입고", "초과입고"])].copy()
    if mismatch.empty:
        st.success("현재 수량 불일치 건이 없습니다.")
        return
    c1, c2 = st.columns(2)
    c1.metric("부족 품목", int((mismatch["item_status"] == "부분입고").sum()))
    c2.metric("초과 품목", int((mismatch["item_status"] == "초과입고").sum()))
    mismatch["차이 설명"] = mismatch.apply(
        lambda r: f"{int(r['remaining_qty']):,}개 부족" if r["remaining_qty"] > 0 else f"{abs(int(r['remaining_qty'])):,}개 초과",
        axis=1,
    )
    show = mismatch[["transaction_date", "order_code", "vendor_name", "chat_name", "product_name", "ordered_qty", "received_qty", "차이 설명", "item_status"]].copy()
    show.columns = ["거래일", "주문번호", "업체", "카톡방", "제품", "주문", "입고", "차이", "상태"]
    st.dataframe(show, hide_index=True, use_container_width=True)
    st.info("부족 수량은 ‘직거래 입고대기’에서 추가 입고하면 자동으로 완료됩니다. 초과 입고는 실제 수량을 확인한 뒤 관리자 기록 정정이 필요합니다.")


def render_completed() -> None:
    st.title("완료 내역")
    st.caption("모든 품목의 주문수량과 누적 입고수량이 정확히 일치한 주문입니다.")
    c1, c2, c3 = st.columns([2, 1, 1])
    with c1:
        search = st.text_input("완료 내역 검색", placeholder="제품, 업체, 카톡방, 주문번호")
    with c2:
        start = st.date_input("거래일 시작", value=date.today() - timedelta(days=180))
    with c3:
        end = st.date_input("거래일 종료", value=date.today())
    lines = cached_order_lines(search)
    summary = summarize_orders(lines)
    completed = summary[summary["order_status"] == "완료"].copy()
    if not completed.empty:
        dt = pd.to_datetime(completed["transaction_date"], errors="coerce").dt.date
        completed = completed[(dt.isna()) | ((dt >= start) & (dt <= end))]
    if completed.empty:
        st.info("조건에 맞는 완료 주문이 없습니다.")
        return
    for _, order in completed.sort_values("last_received_date", ascending=False, na_position="last").iterrows():
        with st.expander(f"{order['vendor_name']} · {order['order_code']} · 완료 {date_text(order['last_received_date'])}"):
            order_lines = lines[lines["order_id"] == order["order_id"]]
            display_order_items(order_lines)
            history = get_receipts_for_order(engine, int(order["order_id"]))
            st.markdown("#### 입고 기록")
            st.dataframe(history, hide_index=True, use_container_width=True)


def product_picker_items(vendor_id: int) -> list[dict[str, Any]]:
    products = get_direct_products(engine, vendor_id=vendor_id)
    product_records = products.to_dict("records")
    product_by_name = {str(p["product_name"]): p for p in product_records}
    options = ["직접 입력"] + list(product_by_name.keys())

    if "new_order_line_count" not in st.session_state:
        st.session_state.new_order_line_count = 1

    c1, c2 = st.columns(2)
    if c1.button("제품 줄 추가", use_container_width=True):
        st.session_state.new_order_line_count += 1
        st.rerun()
    if c2.button("마지막 줄 삭제", use_container_width=True, disabled=st.session_state.new_order_line_count <= 1):
        st.session_state.new_order_line_count -= 1
        st.rerun()

    items: list[dict[str, Any]] = []
    for idx in range(st.session_state.new_order_line_count):
        st.markdown(f"**제품 {idx + 1}**")
        c1, c2, c3 = st.columns([3, 1.2, 1])
        selected = c1.selectbox("제품 선택", options, key=f"new_product_select_{vendor_id}_{idx}")
        record = product_by_name.get(selected)
        if selected == "직접 입력":
            product_name = c1.text_input("새 제품명", key=f"new_custom_name_{vendor_id}_{idx}")
            save_as_product = c1.checkbox("업체 제품목록에도 저장", value=True, key=f"save_product_{vendor_id}_{idx}")
            product_id = None
            default_price = 0
        else:
            product_name = selected
            save_as_product = False
            product_id = int(record["id"])
            default_price = int(record["default_price"]) if pd.notna(record["default_price"]) else 0
        unit_price = c2.number_input("단가", min_value=0, step=100, value=default_price, key=f"new_price_{vendor_id}_{idx}_{selected}")
        ordered_qty = c3.number_input("주문수량", min_value=0, step=1, value=0, key=f"new_qty_{vendor_id}_{idx}")
        items.append(
            {
                "product_id": product_id,
                "product_name": product_name,
                "unit_price": unit_price,
                "ordered_qty": ordered_qty,
                "save_as_product": save_as_product,
            }
        )
        st.divider()
    return items


def render_add_order() -> None:
    st.title("직거래 주문 추가")
    st.caption("카카오톡으로 주문한 내용을 바로 기록하세요. 여러 제품을 한 주문에 함께 추가할 수 있습니다.")
    vendors = get_vendors(engine)
    if vendors.empty:
        st.error("등록된 직거래 업체가 없습니다. 업체·제품 관리에서 먼저 추가하세요.")
        return
    vendor_options = {f"{row['name']} · {row['chat_name'] or '카톡방 미등록'}": int(row["id"]) for _, row in vendors.iterrows()}
    selected_label = st.selectbox("직거래 업체 검색·선택", list(vendor_options.keys()))
    vendor_id = vendor_options[selected_label]
    vendor_row = vendors[vendors["id"] == vendor_id].iloc[0]

    c1, c2 = st.columns(2)
    transaction_date = c1.date_input("거래날짜", value=date.today())
    ordered_by = c2.text_input("주문한 사람", value=actor())
    chat_name = st.text_input("카톡방명", value=str(vendor_row["chat_name"] or ""), key=f"new_order_chat_{vendor_id}")
    notes = st.text_area("주문·입금 메모", placeholder="입금 여부, 배송 안내 등")
    st.markdown("### 주문 제품")
    items = product_picker_items(vendor_id)

    valid_items = [i for i in items if str(i["product_name"]).strip() and int(i["ordered_qty"]) > 0]
    total = sum(int(i["unit_price"]) * int(i["ordered_qty"]) for i in valid_items)
    st.metric("예상 주문금액", money(total))
    if st.button("직거래 주문 저장", type="primary", use_container_width=True):
        try:
            code = create_direct_order(
                engine,
                transaction_date=transaction_date,
                vendor_id=vendor_id,
                chat_name=chat_name,
                ordered_by=ordered_by,
                notes=notes,
                items=items,
                actor=actor(),
            )
            clear_data_cache()
            for key in list(st.session_state.keys()):
                if key.startswith(("new_product_", "new_custom_", "new_price_", "new_qty_", "save_product_")):
                    del st.session_state[key]
            st.session_state.new_order_line_count = 1
            st.success(f"주문을 저장했습니다. 주문번호: {code}")
        except Exception as exc:
            st.error(f"저장하지 못했습니다: {exc}")


def render_master_data() -> None:
    st.title("업체·제품 관리")
    if not is_admin():
        st.info("직원 계정에서는 검색과 조회만 가능합니다. 수정은 관리자 계정으로 로그인하세요.")
    tabs = st.tabs(["직거래 업체", "직거래 제품", "일반 주문처"])

    with tabs[0]:
        search = st.text_input("업체 검색", key="vendor_search")
        vendors = get_vendors(engine, include_inactive=True, search=search)
        display_cols = ["id", "name", "chat_name", "product_count", "active"]
        st.dataframe(vendors[display_cols], hide_index=True, use_container_width=True)
        if is_admin():
            labels = ["새 업체 추가"] + [f"#{int(r['id'])} {r['name']}" for _, r in vendors.iterrows()]
            selected = st.selectbox("추가·수정할 업체", labels)
            row = None
            if selected != "새 업체 추가":
                vendor_id = int(selected.split()[0].replace("#", ""))
                row = vendors[vendors["id"] == vendor_id].iloc[0]
            with st.form("vendor_edit_form"):
                name = st.text_input("업체명", value="" if row is None else str(row["name"]))
                chat = st.text_input("카톡방명", value="" if row is None else str(row["chat_name"] or ""))
                note = st.text_area("거래·입금 메모", value="" if row is None else str(row["transaction_note"] or ""))
                active = st.checkbox("사용 중", value=True if row is None else bool(row["active"]))
                submitted = st.form_submit_button("저장", type="primary")
            if submitted:
                try:
                    upsert_vendor(engine, None if row is None else int(row["id"]), name, chat, note, active, actor())
                    clear_data_cache(); st.success("저장했습니다."); st.rerun()
                except Exception as exc:
                    st.error(str(exc))

    with tabs[1]:
        search = st.text_input("직거래 제품 검색", key="product_search")
        products = get_direct_products(engine, search=search, include_inactive=True)
        st.dataframe(products[["id", "vendor_name", "product_name", "default_price", "active"]], hide_index=True, use_container_width=True)
        if is_admin():
            all_vendors = get_vendors(engine, include_inactive=True)
            vendor_map = {str(r["name"]): int(r["id"]) for _, r in all_vendors.iterrows()}
            labels = ["새 제품 추가"] + [f"#{int(r['id'])} {r['vendor_name']} · {r['product_name']}" for _, r in products.iterrows()]
            selected = st.selectbox("추가·수정할 제품", labels)
            row = None
            if selected != "새 제품 추가":
                product_id = int(selected.split()[0].replace("#", ""))
                row = products[products["id"] == product_id].iloc[0]
            default_vendor = str(all_vendors.iloc[0]["name"]) if row is None else str(row["vendor_name"])
            with st.form("product_edit_form"):
                vendor_name = st.selectbox("업체", list(vendor_map.keys()), index=list(vendor_map.keys()).index(default_vendor))
                name = st.text_input("제품명", value="" if row is None else str(row["product_name"]))
                price = st.number_input("기본 단가", min_value=0, step=100, value=0 if row is None or pd.isna(row["default_price"]) else int(row["default_price"]))
                active = st.checkbox("사용 중", value=True if row is None else bool(row["active"]))
                submitted = st.form_submit_button("저장", type="primary")
            if submitted:
                try:
                    upsert_product(engine, None if row is None else int(row["id"]), vendor_map[vendor_name], name, price, active, actor())
                    clear_data_cache(); st.success("저장했습니다."); st.rerun()
                except Exception as exc:
                    st.error(str(exc))

    with tabs[2]:
        search = st.text_input("일반 주문처 검색", key="source_search")
        sources = get_order_sources(engine, search=search, include_inactive=True)
        st.dataframe(sources[["id", "product_or_brand", "order_channel", "url", "active"]], hide_index=True, use_container_width=True)
        if is_admin():
            labels = ["새 주문처 추가"] + [f"#{int(r['id'])} {r['product_or_brand']}" for _, r in sources.iterrows()]
            selected = st.selectbox("추가·수정할 주문처", labels)
            row = None
            if selected != "새 주문처 추가":
                source_id = int(selected.split()[0].replace("#", ""))
                row = sources[sources["id"] == source_id].iloc[0]
            with st.form("source_edit_form"):
                product_or_brand = st.text_input("브랜드 또는 제품명", value="" if row is None else str(row["product_or_brand"]))
                channel = st.text_input("주문 방법·사이트명", value="" if row is None else str(row["order_channel"]))
                url = st.text_input("사이트 주소", value="" if row is None else str(row["url"] or ""))
                notes = st.text_area("메모", value="" if row is None else str(row["notes"] or ""))
                active = st.checkbox("사용 중", value=True if row is None else bool(row["active"]))
                submitted = st.form_submit_button("저장", type="primary")
            if submitted:
                try:
                    upsert_order_source(engine, None if row is None else int(row["id"]), product_or_brand, channel, url, notes, active, actor())
                    clear_data_cache(); st.success("저장했습니다."); st.rerun()
                except Exception as exc:
                    st.error(str(exc))


def render_backup() -> None:
    st.title("백업·설정")
    mode = database_mode(engine)
    st.subheader("데이터 저장 방식")
    st.write(f"현재: **{mode}**")
    if mode.startswith("SQLite"):
        st.warning("SQLite는 로컬 테스트용입니다. Streamlit Community Cloud에서는 로컬 파일이 영구 보존되지 않을 수 있으므로 실제 운영은 Supabase/PostgreSQL을 연결하세요.")
    else:
        st.success("외부 PostgreSQL 데이터베이스에 연결되어 있어 재배포 후에도 기록이 유지됩니다.")

    st.subheader("전체 엑셀 백업")
    backup = export_database_xlsx(engine)
    st.download_button(
        "현재 데이터 전체 다운로드",
        data=backup,
        file_name=f"옵티마_주문관리_백업_{date.today().isoformat()}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )
    st.caption("정기적으로 백업 파일을 내려받아 별도 보관하는 것을 권장합니다.")

    st.subheader("최근 활동 기록")
    logs = get_activity_log(engine, 100)
    st.dataframe(logs, hide_index=True, use_container_width=True)


if page == "🏠 홈":
    render_home()
elif page == "🔎 통합 검색":
    render_global_search()
elif page == "🛒 일반 주문":
    render_general_orders()
elif page == "📥 직거래 입고대기":
    render_receiving()
elif page == "⚠️ 수량 불일치":
    render_discrepancies()
elif page == "✅ 완료 내역":
    render_completed()
elif page == "➕ 직거래 주문 추가":
    render_add_order()
elif page == "🗂️ 업체·제품 관리":
    render_master_data()
elif page == "💾 백업·설정":
    render_backup()
