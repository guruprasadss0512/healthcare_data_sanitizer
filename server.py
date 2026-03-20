from flask import Flask, request, jsonify
import subprocess
import os

app = Flask(__name__)

PYTHON = r"C:\TTP\Projects\Healthcare_data_Sanitizer\python_scripts\.venv\Scripts\python.exe"
SCRIPT = r"C:\TTP\Projects\Healthcare_data_Sanitizer\python_scripts\process_file.py"
INPUT_DIR = r"C:\TTP\Projects\Healthcare_data_Sanitizer\input_data"

@app.route('/process', methods=['POST'])
def process():
    # Get filename from request, or scan input_data folder
    data = request.json
    filename = data.get('filename') if data else None

    if not filename:
        # Auto-pick first PDF in input_data folder
        files = [f for f in os.listdir(INPUT_DIR) if f.endswith('.pdf')]
        if not files:
            return jsonify({"error": "No PDF files found in input_data"}), 404
        filename = files[0]

    filepath = os.path.join(INPUT_DIR, filename)

    if not os.path.exists(filepath):
        return jsonify({"error": f"File not found: {filepath}"}), 404

    result = subprocess.run(
        [PYTHON, SCRIPT, "--file", filepath],
        capture_output=True,
        text=True
    )

    return jsonify({
        "filename": filename,
        "stdout": result.stdout,
        "stderr": result.stderr,
        "returncode": result.returncode
    })

@app.route('/health', methods=['GET'])
def health():
    return jsonify({"status": "ok"})

if __name__ == '__main__':
    app.run(host='127.0.0.1', port=5680, debug=True)