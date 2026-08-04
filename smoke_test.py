from pathlib import Path
import tempfile

from database import (
    add_receipts,
    build_engine,
    create_direct_order,
    get_order_lines,
    get_order_sources,
    get_vendors,
    initialize_database,
    summarize_orders,
)


def main():
    with tempfile.TemporaryDirectory() as tmp:
        engine = build_engine(f"sqlite:///{Path(tmp) / 'test.db'}")
        initialize_database(engine)
        assert len(get_order_sources(engine)) == 153
        assert len(get_vendors(engine, include_inactive=True)) >= 34
        lines = get_order_lines(engine)
        assert len(lines) == 64
        summary = summarize_orders(lines)
        assert not summary.empty
        vendor_id = int(get_vendors(engine).iloc[0]["id"])
        code = create_direct_order(
            engine,
            transaction_date=None,
            vendor_id=vendor_id,
            chat_name="테스트방",
            ordered_by="테스터",
            notes="스모크 테스트",
            items=[{"product_name": "테스트 제품", "unit_price": 1000, "ordered_qty": 3, "save_as_product": False}],
            actor="테스터",
        )
        created = get_order_lines(engine, search=code)
        item_id = int(created.iloc[0]["item_id"])
        add_receipts(
            engine,
            quantities={item_id: 2},
            received_date=__import__('datetime').date.today(),
            supplier="테스트 업체",
            checked_by="테스터",
            note="부분 입고",
            actor="테스터",
        )
        updated = get_order_lines(engine, search=code)
        assert updated.iloc[0]["item_status"] == "부분입고"
        print("SMOKE TEST PASSED")


if __name__ == "__main__":
    main()
