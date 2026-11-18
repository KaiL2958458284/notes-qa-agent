import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()
client = OpenAI(api_key=os.environ["OPENAI_API_KEY"],
                base_url=os.environ["OPENAI_BASE_URL"])
resp = client.chat.completions.create(
    model=os.environ.get("CHAT_MODEL", "qwen-plus"),
    messages=[{"role": "user", "content": "回复：连接成功"}],
)
print(resp.choices[0].message.content)