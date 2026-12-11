import os
from dotenv import load_dotenv
from openai import OpenAI

# Load API key from the root .env file
load_dotenv()

api_key = os.getenv("OPENAI_API_KEY")

if not api_key:
    raise ValueError("OpenAI API key not found. Check your .env file.")

client = OpenAI(api_key=api_key)


def generate_ai_response(question):
    response = client.responses.create(
        model="gpt-6-luna",
        input=question
    )

    return response.output_text