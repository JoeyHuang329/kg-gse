"""檢查 configs/llm.yaml 的供應商：金鑰是否存在、Groq 模型 ID 是否仍在線上、（可選）送一個極短請求。
用法：python -m kggse.llm_check            只檢查金鑰與 Groq 模型清單（免費）
      python -m kggse.llm_check --ping     對免費供應商各送一個 5 token 的請求
      python -m kggse.llm_check --ping-paid 也對付費供應商送（約 US$0.0001；需 CLAUDE_BUDGET_USD > 0）
不會印出金鑰內容。"""
from __future__ import annotations
import os, sys
from pathlib import Path


def main() -> None:
    import yaml, requests
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass
    cfg = yaml.safe_load(Path("configs/llm.yaml").read_text(encoding="utf-8"))
    groq_ids = None
    if os.environ.get("GROQ_API_KEY"):
        r = requests.get("https://api.groq.com/openai/v1/models",
                         headers={"Authorization": f"Bearer {os.environ['GROQ_API_KEY']}"}, timeout=30)
        groq_ids = {m["id"] for m in r.json().get("data", [])} if r.ok else None
        print(f"Groq /models: HTTP {r.status_code}, {len(groq_ids or [])} models")
    for p in cfg["providers"]:
        has_key = bool(os.environ.get(p["api_key_env"]))
        online = "?" if p["kind"] != "openai_compat" or groq_ids is None else ("yes" if p["model"] in groq_ids else "NO（已下架？）")
        print(f"- {p['name']:18s} key={'yes' if has_key else 'NO'}  model={p['model']}  online={online}  paid={p.get('paid', False)}")
    if groq_ids:
        print("Groq 可用模型（供替換參考）：", ", ".join(sorted(groq_ids)))
    if "--ping" in sys.argv or "--ping-paid" in sys.argv:
        from kggse.llm_client import from_config
        c = from_config()
        for p in c.providers:
            if p.paid and "--ping-paid" not in sys.argv:
                continue
            try:
                out = c.chat([{"role": "user", "content": "回答：好"}], task="ping", max_tokens=5,
                             allow_paid=p.paid, only=[p.name])
                print(f"  ping {p.name}: ok ({out['in_tok']}+{out['out_tok']} tokens, cached={out['cached']})")
            except Exception as e:  # noqa: BLE001
                print(f"  ping {p.name}: FAIL {type(e).__name__}: {str(e)[:120]}")


if __name__ == "__main__":
    main()
