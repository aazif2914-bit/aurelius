"""Morning briefing: store pulse + memory + watchers + approvals, grounded."""
from __future__ import annotations

import time


def build_briefing(memory, store_fn=None) -> str:
    lines = [f"Daily briefing — {time.strftime('%A %d %B, %H:%M')}"]
    # Store
    try:
        fn = store_fn
        if fn is None:
            from .ecommerce import store_status as fn  # deferred
        st = fn()
        lines.append(f"• Store: {st['open_orders']} open orders, {st['low_stock']} low-stock items.")
        for o in (st.get("orders") or [])[:5]:
            lines.append(f"  - order #{o.get('id')} total {o.get('total')} {o.get('currency')}")
    except Exception:
        lines.append("• Store unavailable. Check the WooCommerce connection.")
    # Memory & learning
    lines.append(f"• Memory: {memory.fact_count()} sourced facts, "
                 f"{memory.knowledge_count()} learned items.")
    watchers = memory.list_watchers()
    lines.append(f"• Watchers: {len(watchers)} accounts ({sum(1 for w in watchers if w['approved'])} approved).")
    # Approvals
    pending = memory.pending_approvals()
    if pending:
        lines.append(f"• Approvals waiting ({len(pending)}):")
        for a in pending[:5]:
            lines.append(f"  - #{a['id']} [{a['kind']}] {a['detail'][:140]}")
    else:
        lines.append("• Approvals: none waiting.")
    return "\n".join(lines)
