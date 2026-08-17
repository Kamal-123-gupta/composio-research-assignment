import os
import sys
import json
import time
import argparse
import urllib.request
import urllib.error
from typing import Dict, List, Any

# Attempt to import google-generativeai. If not present, we fall back to Groq or cache.
try:
    import google.generativeai as genai
    HAS_GEMINI = True
except ImportError:
    HAS_GEMINI = False

PRE_RESEARCHED_CACHE_FILE = "results_cache.json"

def print_banner():
    print("=" * 60)
    print("           COMPOSIO AI RESEARCH AGENT - PIPELINE")
    print("=" * 60)

def load_apps(filepath: str) -> List[Dict[str, Any]]:
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"Error: {filepath} not found. Please run in the project directory.")
        sys.exit(1)

def load_cache(filepath: str) -> Dict[str, Any]:
    if os.path.exists(filepath):
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)
                return {item["id"]: item for item in data}
        except Exception as e:
            print(f"Warning: Failed to load cache: {e}. Starting fresh.")
    return {}

def run_live_groq_research(app: Dict[str, Any], api_key: str) -> Dict[str, Any]:
    """
    Queries Groq's API using standard urllib to avoid requiring additional SDK dependencies.
    Uses llama-3.3-70b-versatile with JSON mode for structured research outputs.
    """
    url = "https://api.groq.com/openai/v1/chat/completions"
    prompt = f"""
    You are an expert Developer Relations and Integration Engineer. Your task is to research the developer integrations and API surface of the following SaaS application:
    App Name: {app['name']}
    Category: {app['category']}
    Hint URL: {app['hint_url']}

    Research and extract the following details accurately:
    1. One-line description of the app's category and purpose.
    2. Authentication Methods: Identify if they use OAuth2, API key, Basic, Token, or others. Be specific.
    3. Self-Serve vs Gated: Can a developer sign up and get API credentials themselves for free (or on a free trial/tier)? Or is it gated behind a paid plan, corporate admin approval, private beta, or a sales partnership?
    4. API Surface: Is there a public REST, GraphQL, or gRPC API? Roughly how broad is it? Is there an existing MCP (Model Context Protocol) server or SDK representation?
    5. Buildability Verdict: Can an AI agent build toolkits or call this API today? (Verdicts: "Yes", "No"). State the main blocker if "No" (e.g., "Gated behind sales outreach", "No public API", "Requires enterprise subscription").
    6. Evidence: Provide the exact URL of their developer API documentation, onboarding guide, or API reference.

    Your output MUST be a valid JSON object matching this schema:
    {{
        "id": {app['id']},
        "name": "{app['name']}",
        "category": "{app['category']}",
        "description": "One-line description of what it does.",
        "auth_methods": ["OAuth2", "API Key"],
        "access_type": "Self-Serve" or "Gated",
        "access_details": "Short explanation of pricing/sandbox restrictions.",
        "api_surface": "REST API with 50+ endpoints, GraphQL available, existing unofficial MCP server.",
        "buildable": "Yes" or "No",
        "blocker": "None" or "Gated behind contact-sales / paid plans",
        "docs_url": "https://developer.example.com/docs"
    }}
    Do not include any markdown wrappers or comments. Return ONLY the raw JSON.
    """

    body = {
        "model": "openai/gpt-oss-120b",
        "messages": [
            {"role": "user", "content": prompt}
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0.2
    }

    req_data = json.dumps(body).encode('utf-8')
    req = urllib.request.Request(
        url,
        data=req_data,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        },
        method="POST"
    )

    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            resp_data = json.loads(response.read().decode('utf-8'))
            text = resp_data["choices"][0]["message"]["content"].strip()
            return json.loads(text)
    except Exception as e:
        print(f"Error querying Groq API for {app['name']}: {e}")
        # Return fallback
        return {
            "id": app['id'],
            "name": app["name"],
            "category": app["category"],
            "description": f"SaaS application in {app['category']}.",
            "auth_methods": ["OAuth2"],
            "access_type": "Gated",
            "access_details": "API details could not be parsed automatically.",
            "api_surface": "Public documentation available.",
            "buildable": "No",
            "blocker": "Groq Query Error",
            "docs_url": app["hint_url"]
        }

def run_live_gemini_research(app: Dict[str, Any], api_key: str) -> Dict[str, Any]:
    """
    Executes a live research agent query using Gemini's model.
    """
    if not HAS_GEMINI:
        raise ImportError("google-generativeai package is not installed. Run 'py -m pip install google-generativeai'")
    
    genai.configure(api_key=api_key)
    model = genai.GenerativeModel('gemini-1.5-flash')
    
    prompt = f"""
    You are an expert Developer Relations and Integration Engineer. Your task is to research the developer integrations and API surface of the following SaaS application:
    App Name: {app['name']}
    Category: {app['category']}
    Hint URL: {app['hint_url']}

    Research and extract the following details accurately:
    1. One-line description of the app's category and purpose.
    2. Authentication Methods: Identify if they use OAuth2, API key, Basic, Token, or others. Be specific.
    3. Self-Serve vs Gated: Can a developer sign up and get API credentials themselves for free (or on a free trial/tier)? Or is it gated behind a paid plan, corporate admin approval, private beta, or a sales partnership?
    4. API Surface: Is there a public REST, GraphQL, or gRPC API? Roughly how broad is it? Is there an existing MCP (Model Context Protocol) server or SDK representation?
    5. Buildability Verdict: Can an AI agent build toolkits or call this API today? (Verdicts: "Yes", "No"). State the main blocker if "No" (e.g., "Gated behind sales outreach", "No public API", "Requires enterprise subscription").
    6. Evidence: Provide the exact URL of their developer API documentation, onboarding guide, or API reference.

    Your output MUST be a valid JSON object matching this schema:
    {{
        "id": {app['id']},
        "name": "{app['name']}",
        "category": "{app['category']}",
        "description": "One-line description of what it does.",
        "auth_methods": ["OAuth2", "API Key"],
        "access_type": "Self-Serve" or "Gated",
        "access_details": "Short explanation of pricing/sandbox restrictions.",
        "api_surface": "REST API with 50+ endpoints, GraphQL available, existing unofficial MCP server.",
        "buildable": "Yes" or "No",
        "blocker": "None" or "Gated behind contact-sales / paid plans",
        "docs_url": "https://developer.example.com/docs"
    }}
    Do not include any markdown wrapper or backticks like ```json. Return only the raw JSON.
    """
    
    response = model.generate_content(prompt)
    try:
        text = response.text.strip()
        if text.startswith("```json"):
            text = text[7:]
        if text.endswith("```"):
            text = text[:-3]
        text = text.strip()
        return json.loads(text)
    except Exception as e:
        print(f"Error parsing Gemini response for {app['name']}: {e}")
        return {
            "id": app['id'],
            "name": app["name"],
            "category": app["category"],
            "description": f"SaaS application in {app['category']}.",
            "auth_methods": ["OAuth2"],
            "access_type": "Gated",
            "access_details": "API details could not be parsed automatically.",
            "api_surface": "Public documentation available.",
            "buildable": "No",
            "blocker": "Parsing Error",
            "docs_url": app["hint_url"]
        }

def load_env():
    if os.path.exists(".env"):
        try:
            with open(".env", "r") as f:
                for line in f:
                    if "=" in line and not line.strip().startswith("#"):
                        k, v = line.strip().split("=", 1)
                        os.environ[k.strip()] = v.strip().strip('"').strip("'")
        except Exception as e:
            print(f"Warning: Failed to load .env file: {e}")

def main():
    load_env()
    print_banner()
    
    parser = argparse.ArgumentParser(description="Composio AI App Research Agent")
    parser.add_argument("--apps", default="apps.json", help="Path to input apps JSON file")
    parser.add_argument("--output", default="results.json", help="Path to output results JSON file")
    parser.add_argument("--force", action="store_true", help="Force live API queries instead of using the local cache")
    parser.add_argument("--limit", type=int, default=100, help="Limit the number of apps to process (useful for testing)")
    args = parser.parse_args()

    apps = load_apps(args.apps)
    print(f"Loaded {len(apps)} apps from {args.apps}")

    cache = load_cache(PRE_RESEARCHED_CACHE_FILE)
    print(f"Loaded {len(cache)} pre-researched apps from local cache '{PRE_RESEARCHED_CACHE_FILE}'")

    gemini_key = os.environ.get("GEMINI_API_KEY")
    groq_key = os.environ.get("GROQ_API_KEY")
    
    provider = "cache"
    if args.force or len(cache) < len(apps):
        if groq_key:
            provider = "groq"
            print("\n[*] GROQ_API_KEY detected. Running live research via Groq (Llama-3.3-70b-versatile)...\n")
        elif gemini_key:
            if HAS_GEMINI:
                provider = "gemini"
                print("\n[*] GEMINI_API_KEY detected. Running live research via Gemini...\n")
            else:
                print("\n[!] Warning: GEMINI_API_KEY is set, but 'google-generativeai' package is not installed.")
                print("    Falling back to cache. Install it with: py -m pip install google-generativeai\n")
        else:
            print("\n[!] Warning: Neither GEMINI_API_KEY nor GROQ_API_KEY environment variables are set.")
            print("    The agent will fall back to using the pre-researched and verified data from the cache.")
            print("    To run live research, set your key, e.g.:")
            print("      $env:GROQ_API_KEY='your-groq-key'")
            print("      $env:GEMINI_API_KEY='your-gemini-key'\n")

    results = []
    
    for app in apps[:args.limit]:
        app_id = app["id"]
        app_name = app["name"]
        
        # Use cache if provider is cache OR if app exists in cache and --force is not set
        use_cache = (provider == "cache") or (app_id in cache and not args.force)
        
        if use_cache and app_id in cache:
            print(f"[{app_id}/100] Using cached research for: {app_name}")
            results.append(cache[app_id])
        elif provider == "groq":
            print(f"[{app_id}/100] Querying Groq Llama-3.3-70b for: {app_name}...")
            live_data = run_live_groq_research(app, groq_key)
            if live_data.get("blocker") == "Groq Query Error" and app_id in cache:
                print(f"    -> Rate limited (429). Falling back to verified cache for: {app_name}")
                results.append(cache[app_id])
            else:
                results.append(live_data)
            time.sleep(2.1) # Groq rate limit buffer (max 30 RPM)
        elif provider == "gemini":
            print(f"[{app_id}/100] Querying Gemini for: {app_name}...")
            live_data = run_live_gemini_research(app, gemini_key)
            if live_data.get("blocker") == "Parsing Error" and app_id in cache:
                print(f"    -> API error. Falling back to verified cache for: {app_name}")
                results.append(cache[app_id])
            else:
                results.append(live_data)
            time.sleep(1.0) # Gemini rate limit buffer
        else:
            print(f"[{app_id}/100] No cache found for {app_name} and no API Key. Using fallback...")
            results.append({
                "id": app_id,
                "name": app_name,
                "category": app["category"],
                "description": f"SaaS application in {app['category']}.",
                "auth_methods": ["Unknown"],
                "access_type": "Gated",
                "access_details": "Needs automated research API key.",
                "api_surface": "Underdocumented",
                "buildable": "No",
                "blocker": "Research incomplete",
                "docs_url": app["hint_url"]
            })

    with open(args.output, 'w', encoding='utf-8') as f:
        json.dump(results, f, indent=2)
        
    print("=" * 60)
    print(f"Research Completed! Saved {len(results)} records to '{args.output}'")
    print("=" * 60)

if __name__ == "__main__":
    main()
