import os
import json
import requests
import sys
from openai import OpenAI

# Required Environment variables injected by validator
API_BASE_URL = os.environ.get("API_BASE_URL")
API_KEY = os.environ.get("API_KEY")
MODEL_NAME = os.environ.get("MODEL_NAME", "gpt-3.5-turbo")
SPACE_URL = os.environ.get("SPACE_URL", "https://tanishkushwah72-verity-human-verification.hf.space")

def log_start(task, env, model):
        print(f"[START] {json.dumps({'task': task, 'env': env, 'model': model})}", flush=True)

def log_step(step, action, reward, done, error=None):
        payload = {'step': step, 'action': action, 'reward': reward, 'done': done}
        if error:
                    payload['error'] = error
                print(f"[STEP] {json.dumps(payload)}", flush=True)

def log_end(success, steps, score, rewards):
        print(f"[END] {json.dumps({'success': success, 'steps': steps, 'score': score, 'rewards': rewards})}", flush=True)

def llm_priority(client, obs):
        prompt = f"""You are a senior developer prioritizing pull requests.
        PR Title: {obs.get('pr_title', '')}
        Description: {obs.get('pr_description', '')}
        Files changed: {obs.get('files_changed', 0)}
        Labels: {obs.get('labels', [])}
        Author: {obs.get('author', '')}

        Return only an integer 0 (Low), 1 (Medium), or 2 (High)."""

    # Do not catch exceptions quietly here! Let it raise so the test crashes visibly instead of secretly failing API proxy.
    resp = client.chat.completions.create(
                model=MODEL_NAME,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.0
    )
    content = resp.choices[0].message.content.strip()
    import re
    match = re.search(r'\d+', content)
    if match:
                 return int(match.group())
            return 1

def evaluate_task(client, task, episodes=3):
        # Session Reset - crash visibly if space is unreachable
        reset_res = requests.post(f"{SPACE_URL}/reset", json={"task": task}, timeout=15)
    reset_res.raise_for_status()
    sess = reset_res.json().get("session_id")

    total_reward = 0.0
    rewards = []

    for ep in range(episodes):
                obs_res = requests.post(f"{SPACE_URL}/reset", json={"session_id": sess, "task": task}, timeout=15)
                obs_res.raise_for_status()
                obs = obs_res.json().get("observation", {})

        action = llm_priority(client, obs)

        # Step the environment - FIX: session_id goes in query params, priority goes in JSON body alone
        step_res = requests.post(f"{SPACE_URL}/step?session_id={sess}", json={"priority": action}, timeout=15)
        step_res.raise_for_status()

        result = step_res.json()
        reward = result.get("reward", 0.0)
        done = result.get("done", True)

        total_reward += reward
        rewards.append(reward)

        log_step(step=ep + 1, action=str(action), reward=reward, done=done)

        # Re-create session for next episode if done
        if done and ep < episodes - 1:
                        next_sess_res = requests.post(f"{SPACE_URL}/reset", json={"task": task}, timeout=15)
                        next_sess_res.raise_for_status()
                        sess = next_sess_res.json().get("session_id")

    avg_score = total_reward / episodes if episodes > 0 else 0.0
    return avg_score, rewards

def main():
        if not API_BASE_URL or not API_KEY:
                    print("ERROR: API_BASE_URL and API_KEY environment variables must be set.", file=sys.stderr)
                    sys.exit(1)

    # Safeguard: ensure base url ends with /v1/ to prevent proxy 404 tracking errors with openai client API
    base_url = API_BASE_URL
    if base_url and not base_url.endswith("/v1") and not base_url.endswith("/v1/"):
                base_url = base_url.rstrip("/") + "/v1/"

    client = OpenAI(base_url=base_url, api_key=API_KEY)

    tasks = ["easy", "medium", "hard"]

    for task in tasks:
                log_start(task=task, env="pr-priority-pilot", model=MODEL_NAME)
                score, rewards = evaluate_task(client, task, episodes=3)
                success = score > 0.0  # Or appropriately scaled
        log_end(success=success, steps=len(rewards), score=score, rewards=rewards)

if __name__ == "__main__":
        main()
    
