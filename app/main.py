import sys
from app.agent import run_agent

def main():
    mode = "default"
    if len(sys.argv) == 3 and sys.argv[1] == "--mode":
        mode = sys.argv[2]
    elif len(sys.argv) != 1:
        print("用法: python -m app.main [--mode agent]")
        return
    if mode not in ("default", "agent"):
        print("错误：mode 只能是 default 或 agent")
        return

    enable_search_notes = mode == "agent"
    if enable_search_notes:
        print("笔记问答 Agent（实验模式）")
    else:
        print("笔记问答助手")
    history: list[dict] = []
    while True:
        try:
            q = input("\n你> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if q.lower() in ("exit", "quit", "q"):
            break
        if not q:
            continue
        answer = run_agent(q, history, enable_search_notes=enable_search_notes)
        print(f"\nAgent> {answer}")
        history.append({"role": "user", "content": q})
        history.append({"role": "assistant", "content": answer})
        history = history[-10:]

if __name__ == "__main__":
    main()