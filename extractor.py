import json
import os
import requests
import ollama
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

def load_expected_schema():
    with open('output_format.json', 'r') as f:
        return json.load(f)

def build_json_schema(for_openrouter=False):
    schema_template = load_expected_schema()
    data_properties = {}
    for key, val in schema_template.items():
        if for_openrouter:
            data_properties[key] = {"type": "string"}
        else:
            data_properties[key] = {"type": ["string", "null"]}
            
    json_schema = {
        "type": "object",
        "properties": {
            "thinking_steps": {
                "type": "string",
                "description": "Step by step thinking process before extracting data."
            },
            "data": {
                "type": "object",
                "properties": data_properties,
                "required": list(data_properties.keys())
            },
            "references": {
                "type": "object",
                "additionalProperties": True if for_openrouter else {
                    "type": "object",
                    "properties": {
                        "file_name": {"type": "string"},
                        "page": {"type": "integer"},
                        "quote": {"type": "string"}
                    }
                }
            }
        },
        "required": ["thinking_steps", "data", "references"]
    }
    return json_schema


def extract_data_from_text(pdf_text: str, current_data: dict, current_references: dict, model_name="minimax/minimax-m3"):
    is_openrouter = model_name.startswith("minimax/")
    json_schema = build_json_schema(for_openrouter=is_openrouter)


    system_prompt = "You are a highly precise data extraction system. You must ONLY output a valid JSON object matching the provided schema exactly. Do not invent any keys."
    
    user_prompt = f"""--- PDF TEXT START ---
{pdf_text}
--- PDF TEXT END ---

We are iteratively extracting data from multiple PDFs.
Here is the current state of our extracted data:
{json.dumps(current_data, indent=2)}

Here are the current references we have collected:
{json.dumps(current_references, indent=2)}

Your task:
1. Examine the PDF text.
2. Look at the current state of the extracted data.
3. If you find information in the PDF text that belongs to a field which is currently `null`, update that field with the new information.
4. DO NOT change any fields that already have a non-null value. Keep them exactly the same.
5. If you update a field, add or update its reference in the "references" object with the file name, page number, and the quote from the text. Keep existing references for fields you didn't change.

Return the completely updated JSON structure containing "thinking_steps", "data" and "references" keys.
"""

    if model_name.startswith("minimax/"):
        api_key = os.getenv("OPENROUTER_KEY")
        if not api_key:
            raise ValueError("OPENROUTER_KEY is not set in the environment variables.")
            
        url = "https://openrouter.ai/api/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/pushkar/extractor",
            "X-Title": "PDF Data Extractor"
        }
        
        payload = {
            "model": model_name,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "data_extractor",
                    "schema": json_schema
                }
            },
            "temperature": 0.0,
            "stream": True
        }
        
        response = requests.post(url, headers=headers, json=payload, stream=True)
        response.raise_for_status()
        
        for line in response.iter_lines():
            if line:
                decoded_line = line.decode('utf-8')
                if decoded_line.startswith("data: "):
                    data_str = decoded_line[6:]
                    if data_str == "[DONE]":
                        break
                    try:
                        json_data = json.loads(data_str)
                        choices = json_data.get('choices', [])
                        if choices:
                            content = choices[0].get('delta', {}).get('content', '')
                            if content:
                                yield content
                    except json.JSONDecodeError:
                        continue

                elif decoded_line.startswith(": OPENROUTER PROCESSING"):
                    continue
    else:
        response = ollama.chat(
            model=model_name,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            format=json_schema,
            options={"temperature": 0.0},
            stream=True
        )

        for chunk in response:
            if 'message' in chunk and 'content' in chunk['message']:
                yield chunk['message']['content']
