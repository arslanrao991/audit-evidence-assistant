"""Step 2.1: turn one sentence into numbers (an "embedding").

    python scripts/step_2_1_first_embedding.py
"""

import os

from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from dotenv import load_dotenv
from openai import AzureOpenAI

# 1. SETTINGS: read .env, so os.environ knows the address and the model name.
load_dotenv()

# 2. SIGN IN: use your `az login` session instead of an API key.
#    The long URL means "I want a pass for Azure's AI services".
get_pass = get_bearer_token_provider(
    DefaultAzureCredential(), "https://cognitiveservices.azure.com/.default"
)

# 3. CONNECT: create a client that knows where to call and how to sign in.
client = AzureOpenAI(
    azure_endpoint=os.environ["AZURE_OPENAI_ENDPOINT"],
    api_version=os.environ["AZURE_OPENAI_API_VERSION"],
    azure_ad_token_provider=get_pass,
)

# 4. ASK: send one sentence to the embedding model.
sentence = "Misstatements below the clearly trivial threshold need not be accumulated."
response = client.embeddings.create(
    model=os.environ["AZURE_OPENAI_EMBEDDING_DEPLOYMENT"],
    input=sentence,
)

# 5. LOOK: the answer is one long list of numbers.
vector = response.data[0].embedding
print("Sentence      :", sentence)
print("How many      :", len(vector), "numbers")
print("First five    :", [round(n, 4) for n in vector[:5]])
print("Tokens billed :", response.usage.total_tokens)
