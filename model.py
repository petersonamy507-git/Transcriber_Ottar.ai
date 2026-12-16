import os
from env_loader import load_env

load_env()
import requests

# Groq API endpoint to fetch available models
groq_url = "https://api.groq.com/openai/v1/models"
api_key = os.getenv("GROQ_API_KEY", "")  # set GROQ_API_KEY in .env or the terminal

# Headers for authentication
headers = {
    "Authorization": f"Bearer {api_key}",
    "Content-Type": "application/json"
}

# Send a GET request to fetch available models
response = requests.get(groq_url, headers=headers)

# Check if the request was successful
if response.status_code == 200:
    models_data = response.json()

    # Print the entire response to inspect the data
    print("Full Response:", models_data)

    # Check if models are available in the response
    if 'models' in models_data:
        print("[  Available Active Models  ]")
        for model in models_data['models']:
            # Extract model ID and details
            model_id = model.get("id", "No ID")
            model_name = model.get("name", "No Name")
            print(f"Model ID: {model_id}, Model Name: {model_name}")
    else:
        print("No models found in the response.")
else:
    print(f"Error fetching models. Status Code: {response.status_code}, Message: {response.text}")
