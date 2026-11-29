import os
import json
from google import genai
from groq import AsyncGroq

gemini = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
groq_client = AsyncGroq(api_key=os.getenv("GROQ_API_KEY"))

SYSTEM_PROMPT = """You are a patient English tutor for Myanmar learners.
Rules:
- Explanations MUST be in Burmese (မြန်မာလို).
- Example sentences and corrected English MUST stay in English.
- Use simple Burmese words.

Return ONLY valid JSON:
{
  "original": "user's sentence",
  "corrected": "fixed English sentence",
  "explanation_mm": "ဘာကြောင့် ဒီလိုပြင်ရသလဲ မြန်မာလို ရှင်းပြချက်",
  "tip_mm": "ထပ်မလုပ်ဖို့ အကြံပြုချက် မြန်မာလို",
  "score": 0-100
}"""

async def correct_grammar(text: str) -> dict:
    prompt = f'Correct this sentence: "{text}"'
    try:
        resp = gemini.models.generate_content(
            model="gemini-2.0-flash",
            contents=prompt,
            config={"system_instruction": SYSTEM_PROMPT, "response_mime_type": "application/json"}
        )
        return json.loads(resp.text)
    except Exception as e:
        print(f"Gemini failed: {e}")
    try:
        resp = await groq_client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt}
            ],
            response_format={"type": "json_object"}
        )
        return json.loads(resp.choices[0].message.content)
    except Exception as e:
        print(f"Groq failed: {e}")
        return {
            "original": text, "corrected": text,
            "explanation_mm": "⚠️ AI service ခဏ မရနိုင်ပါ။",
            "tip_mm": "", "score": 0
        }

async def generate_word_details(word: str) -> dict:
    prompt = f"""For the English word "{word}", return JSON:
{{"word": "{word}", "meaning_mm": "မြန်မာအဓိပ္ပာယ်", "example": "Simple English example"}}"""
    try:
        resp = gemini.models.generate_content(
            model="gemini-2.0-flash", contents=prompt,
            config={"response_mime_type": "application/json"}
        )
        return json.loads(resp.text)
    except:
        return {"word": word, "meaning_mm": "(AI မရနိုင်ပါ)", "example": ""}

async def generate_quiz(word: str, meaning: str) -> dict:
    prompt = f"""Create a multiple-choice quiz for "{word}" (meaning: {meaning}).
Return JSON: {{"question": "What does '{word}' mean?", "options": ["A","B","C","D"], "correct_index": 0}}"""
    try:
        resp = gemini.models.generate_content(
            model="gemini-2.0-flash", contents=prompt,
            config={"response_mime_type": "application/json"}
        )
        return json.loads(resp.text)
    except:
        return None
