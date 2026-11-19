from app.agent import run_agent

def main():
    print("笔记问答 Agent（输入 exit/quit 退出）")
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
        answer = run_agent(q, history)
        print(f"\nAgent> {answer}")
        history.append({"role": "user", "content": q})
        history.append({"role": "assistant", "content": answer})
        history = history[-10:]

if __name__ == "__main__":
    main()