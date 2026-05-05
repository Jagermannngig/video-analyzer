"""
Video Analyzer — uploads video to Gemini and gets full analysis (audio + visual).

Setup:
    pip install google-genai

Usage:
    GEMINI_API_KEY=... python analyze_video.py <video.mp4> [prompt]

Get API key: https://aistudio.google.com/apikey
"""

import sys
import os
import time
from pathlib import Path


def main():
    if len(sys.argv) < 2:
        print("Usage: python analyze_video.py <video.mp4> [custom_prompt]")
        sys.exit(1)

    video_path = sys.argv[1]
    custom_prompt = sys.argv[2] if len(sys.argv) > 2 else None

    if not os.path.exists(video_path):
        print(f"File not found: {video_path}")
        sys.exit(1)

    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("Set GEMINI_API_KEY environment variable.")
        print("Get key at: https://aistudio.google.com/apikey")
        sys.exit(1)

    from google import genai
    from google.genai import types

    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=600_000),  # 10 min timeout
    )

    video_name = Path(video_path).name
    file_size_mb = os.path.getsize(video_path) / 1024 / 1024
    print(f"\n=== Video Analyzer (Gemini) ===")
    print(f"File: {video_name} ({file_size_mb:.1f} MB)\n")

    # Check if file already uploaded (pass file name as 3rd arg to reuse)
    existing_file_name = sys.argv[3] if len(sys.argv) > 3 else None

    if existing_file_name:
        print(f"Reusing uploaded file: {existing_file_name}")
        video_file = client.files.get(name=existing_file_name)
    else:
        print("Uploading video to Gemini...")
        with open(video_path, "rb") as f:
            video_file = client.files.upload(
                file=f,
                config=types.UploadFileConfig(
                    mime_type="video/mp4",
                    display_name=video_name,
                )
            )
        print(f"Uploaded: {video_file.name}, state: {video_file.state}")

    # Wait for processing
    print("Waiting for Gemini to process video", end="", flush=True)
    while video_file.state.name == "PROCESSING":
        time.sleep(3)
        video_file = client.files.get(name=video_file.name)
        print(".", end="", flush=True)
    print()

    if video_file.state.name == "FAILED":
        print(f"Video processing failed: {video_file.state}")
        sys.exit(1)

    print(f"Video ready. File: {video_file.name}")

    # Build prompt
    if custom_prompt:
        prompt = custom_prompt
    else:
        prompt = (
            "Пожалуйста, проанализируй это видео детально:\n\n"
            "1. **Что происходит на экране** — интерфейс, действия пользователя, данные\n"
            "2. **Аудио** — что говорится, ключевые фразы\n"
            "3. **Функциональность** — если это UI/инструмент, опиши как он работает\n"
            "4. **Ключевые наблюдения** — важные моменты, данные, выводы\n\n"
            "Отвечай на русском языке."
        )

    # Analyze
    # Try models in order — free tier limits vary
    models_to_try = ["gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.0-flash"]
    response = None
    for model_id in models_to_try:
        print(f"\nSending to Gemini ({model_id})...")
        try:
            response = client.models.generate_content(
                model=model_id,
                contents=[
                    types.Part.from_uri(
                        file_uri=video_file.uri,
                        mime_type="video/mp4",
                    ),
                    prompt,
                ]
            )
            break
        except Exception as e:
            print(f"  {model_id} failed: {e}")
            time.sleep(5)

    if response is None:
        print("All models failed.")
        sys.exit(1)

    analysis = response.text

    # Output
    print("\n" + "="*60)
    print("ANALYSIS")
    print("="*60)
    print(analysis)

    # Save
    output_path = Path(video_path).stem + "_analysis.md"
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(f"# Video Analysis: {video_name}\n\n")
        f.write(analysis)
        f.write("\n")

    print(f"\nSaved to: {output_path}")

    # Cleanup uploaded file
    try:
        client.files.delete(name=video_file.name)
        print(f"Cleaned up remote file: {video_file.name}")
    except Exception:
        pass


if __name__ == "__main__":
    main()
