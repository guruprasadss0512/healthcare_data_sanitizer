import argparse
import os
import sys
import json
import pandas as pd
import pdfplumber
import pytesseract
from PIL import Image

# Presidio imports for the Governance Tier
from presidio_analyzer import AnalyzerEngine, PatternRecognizer, Pattern
from presidio_anonymizer import AnonymizerEngine

# LangChain imports for the Extraction Tier
from langchain_community.llms import Ollama
from langchain.output_parsers import PydanticOutputParser
from langchain.prompts import PromptTemplate
from pydantic import BaseModel, Field
from typing import Optional

# --- Windows Specific Configuration ---
pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'

# Initialize Presidio engines
analyzer = AnalyzerEngine()
anonymizer = AnonymizerEngine()

# Custom pattern for our mock SSN
mock_ssn_pattern = Pattern(name="mock_ssn_regex", regex=r"\d{3}-\d{2}-\d{4}", score=0.85)
mock_ssn_recognizer = PatternRecognizer(supported_entity="US_SSN", patterns=[mock_ssn_pattern])
analyzer.registry.add_recognizer(mock_ssn_recognizer)

# --- EXTRACTION TIER SETUP ---
class PatientRecord(BaseModel):
    patient_name: str = Field(description="The redacted name of the patient, exactly as it appears (e.g., <PERSON>)")
    ssn: Optional[str] = Field(description="The redacted SSN, exactly as it appears (e.g., <US_SSN>)")
    date: str = Field(description="Date of the consultation")
    reason_for_visit: str = Field(description="Primary reason for the medical visit")
    diagnosis: str = Field(description="The diagnosis provided")
    plan: str = Field(description="The recommended treatment plan")

llm = Ollama(model="phi3")
parser = PydanticOutputParser(pydantic_object=PatientRecord)
prompt_template = PromptTemplate(
    template="Extract the medical record information from the following sanitized text. Do not include any conversational filler.\n{format_instructions}\n\nSanitized Text:\n{text}\n",
    input_variables=["text"],
    partial_variables={"format_instructions": parser.get_format_instructions()},
)

# --- CORE FUNCTIONS ---
def sanitize_text(text):
    if not text or not text.strip():
        return text
    results = analyzer.analyze(text=text, entities=["PERSON", "PHONE_NUMBER", "US_SSN"], language='en')
    anonymized_result = anonymizer.anonymize(text=text, analyzer_results=results)
    return anonymized_result.text

def extract_structured_json(sanitized_text):
    try:
        _input = prompt_template.format_prompt(text=sanitized_text)
        output = llm.invoke(_input.to_string())
        parsed_record = parser.parse(output)
        return parsed_record.model_dump() # Converts Pydantic model to a standard dictionary
    except Exception as e:
        return {"error": "Failed to parse JSON", "raw_output": str(e)}

def extract_from_pdf(file_path):
    text = ""
    try:
        with pdfplumber.open(file_path) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    text += page_text + "\n"
    except Exception as e:
        print(json.dumps({"error": f"Error reading PDF: {e}"}))
        sys.exit(1)
    return text

def extract_from_image(file_path):
    try:
        image = Image.open(file_path)
        text = pytesseract.image_to_string(image)
    except Exception as e:
        print(json.dumps({"error": f"Error reading Image: {e}"}))
        sys.exit(1)
    return text

def extract_from_excel(file_path):
    try:
        df = pd.read_excel(file_path)
        text = df.to_markdown(index=False) 
    except Exception as e:
        print(json.dumps({"error": f"Error reading Excel: {e}"}))
        sys.exit(1)
    return text

def process_file(file_path):
    if not os.path.exists(file_path):
        print(json.dumps({"error": f"File not found at {file_path}"}))
        sys.exit(1)

    _, ext = os.path.splitext(file_path)
    ext = ext.lower()

    raw_text = ""
    if ext == '.pdf':
        raw_text = extract_from_pdf(file_path)
    elif ext in ['.jpg', '.jpeg', '.png']:
        raw_text = extract_from_image(file_path)
    elif ext in ['.xlsx', '.xls', '.csv']:
        raw_text = extract_from_excel(file_path)
    else:
        print(json.dumps({"error": f"Unsupported file format {ext}"}))
        sys.exit(1)

    # 1. Redact PII
    sanitized_text = sanitize_text(raw_text)
    
    # 2. Extract JSON using LLM
    structured_data = extract_structured_json(sanitized_text)

    # 3. Print the final JSON string to stdout for your Flask app to capture
    print(json.dumps(structured_data, indent=2))

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Healthcare Data Sanitizer")
    parser.add_argument('--file', type=str, required=True, help="Absolute path to the input file")
    args = parser.parse_args()

    process_file(args.file)