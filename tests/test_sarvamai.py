import os
from openai import OpenAI

key = os.environ["SARVAM_API_KEY"]
print("key length:", len(key), "| repr ends:", repr(key[-3:]))

c = OpenAI(base_url="https://api.sarvam.ai/v1", api_key=key, timeout=30)
try:
    r = c.chat.completions.create(
        model="sarvam-105b",
        messages=[{"role": "user", "content": "hi"}],
        max_tokens=1024,
    )
    print("OK:", r.choices[0].message.content)
except Exception as e:
    print(type(e).__name__, e)
    cause = e.__cause__
    while cause:
        print("cause:", type(cause).__name__, cause)
        cause = cause.__cause__