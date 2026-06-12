"""
Model service for SpeakSQL.
Loads the fine-tuned LoRA model (Qwen2.5-Coder-7B-Instruct + LoRA adapter)
and generates SQL from natural language queries.
"""

import os
import re
import json

# Path to the trained LoRA adapter
MODEL_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "results", "lora_model")

SYSTEM_PROMPT = (
    "You are an expert Text-to-SQL model. Your goal is to generate a valid SQLite query "
    "to answer the user's question, using ONLY the tables, columns, and relationships "
    "shown in the provided schema. "
    "Do NOT invent identifiers (tables or columns) that do not exist. "
    "Output only the SQL query code, without any markdown formatting or explanation."
)

# Patterns that indicate dangerous SQL operations
DANGEROUS_PATTERNS = [
    r'\bDELETE\b',
    r'\bDROP\b',
    r'\bTRUNCATE\b',
    r'\bALTER\b',
    r'\bUPDATE\b.*\bSET\b',
]


def is_dangerous_sql(sql: str) -> bool:
    """Check if a SQL query contains potentially dangerous operations."""
    sql_upper = sql.upper()
    for pattern in DANGEROUS_PATTERNS:
        if re.search(pattern, sql_upper):
            return True
    return False


class ModelService:
    """
    Manages the NL2SQL model.
    Loads the real LoRA model on MPS (Apple Silicon) or CPU.
    """

    def __init__(self):
        self.model = None
        self.tokenizer = None
        self.device = None
        self.mode = "loading"  # "model" or "error"
        # Model loading happens in background to not block startup
        # Call load_model() explicitly or it will load on first request

    def load_model(self):
        """Load the LoRA model. Call this explicitly or it auto-loads on first request."""
        model_path = os.path.abspath(MODEL_PATH)

        if not os.path.exists(model_path):
            print(f"❌ Model not found at {model_path}")
            self.mode = "error"
            return

        # Set environment variable to avoid OpenMP conflict on macOS
        os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"

        try:
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer
            from peft import PeftModel

            # Read adapter config to find base model
            config_path = os.path.join(model_path, "adapter_config.json")
            with open(config_path, "r") as f:
                adapter_config = json.load(f)

            # Optional override for smaller models on limited hardware
            override_model_id = os.environ.get("SPEAKSQL_BASE_MODEL", "").strip()
            use_lora = True

            # The base model is the 4-bit quantized version from Unsloth.
            # On Mac (no CUDA), we load the NON-quantized version instead.
            base_model_id = adapter_config.get("base_model_name_or_path", "")
            
            # Map the bnb-4bit model to its full-precision equivalent
            if "bnb-4bit" in base_model_id or "unsloth/" in base_model_id:
                # Strip unsloth prefix and bnb-4bit suffix
                clean_name = base_model_id.replace("unsloth/", "").replace("-bnb-4bit", "")
                base_model_id = f"Qwen/{clean_name}"

            if override_model_id:
                if override_model_id != base_model_id:
                    use_lora = False
                base_model_id = override_model_id

            print(f"⏳ Loading base model: {base_model_id}")
            print(f"⏳ LoRA adapter from: {model_path}")
            if not use_lora:
                print("⚠️  LoRA adapter disabled for overridden base model")

            # Determine device
            if torch.backends.mps.is_available():
                self.device = "mps"
                print("🍎 Using Apple Silicon MPS acceleration")
            else:
                self.device = "cpu"
                print("💻 Using CPU (will be slower)")

            # Load tokenizer from the LoRA adapter (has the right chat template)
            print("⏳ Loading tokenizer...")
            tokenizer_source = model_path if use_lora else base_model_id
            self.tokenizer = AutoTokenizer.from_pretrained(
                tokenizer_source,
                trust_remote_code=True,
            )

            # Load base model in float16 (fits in 24GB unified memory)
            print("⏳ Loading base model weights (this may take a few minutes on first run)...")
            base_model = AutoModelForCausalLM.from_pretrained(
                base_model_id,
                torch_dtype=torch.float16,
                device_map=self.device,
                trust_remote_code=True,
            )

            if use_lora:
                # Apply LoRA adapter
                print("⏳ Applying LoRA adapter...")
                self.model = PeftModel.from_pretrained(
                    base_model,
                    model_path,
                    torch_dtype=torch.float16,
                )
            else:
                self.model = base_model

            self.model.eval()

            self.mode = "model"
            print("✅ LoRA model loaded successfully!")
            print(f"   Device: {self.device} | Dtype: float16")

        except Exception as e:
            print(f"❌ Model loading failed: {e}")
            import traceback
            traceback.print_exc()
            self.mode = "error"

    def _ensure_loaded(self):
        """Lazy-load the model on first request if not already loaded."""
        if self.mode == "loading":
            self.load_model()

    def generate_sql(self, schema: str, question: str, chat_history: list = None, db_type: str = "postgresql") -> str:
        """
        Generate SQL from a natural language question using the real model.
        """
        self._ensure_loaded()

        if self.mode != "model":
            return f"-- Model not available (status: {self.mode}). Please check the server logs."

        try:
            import torch

            # Build the chat messages
            messages = [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"Schema:\n{schema}\n\nQuestion:\n{question}"},
            ]

            # Tokenize using the chat template
            inputs = self.tokenizer.apply_chat_template(
                messages,
                tokenize=True,
                add_generation_prompt=True,
                return_tensors="pt",
            )

            # Handle both tensor and dict outputs
            if isinstance(inputs, dict):
                input_ids = inputs["input_ids"].to(self.device)
            else:
                input_ids = inputs.to(self.device)

            # Generate
            with torch.no_grad():
                outputs = self.model.generate(
                    input_ids=input_ids,
                    max_new_tokens=256,
                    use_cache=True,
                    temperature=0.0,
                    do_sample=False,
                )

            # Decode the full output
            pred_raw = self.tokenizer.decode(outputs[0], skip_special_tokens=False)

            # Extract only the assistant's response
            if "<|im_start|>assistant" in pred_raw:
                sql = pred_raw.split("<|im_start|>assistant")[-1]
                sql = sql.replace("<|im_end|>", "").strip()
            else:
                # Fallback: take everything after the last prompt token
                new_tokens = outputs[0][input_ids.shape[-1]:]
                sql = self.tokenizer.decode(new_tokens, skip_special_tokens=True).strip()

            # Clean up any markdown formatting
            sql = sql.replace("```sql", "").replace("```", "").strip()

            return sql

        except Exception as e:
            return f"-- Error generating SQL: {str(e)}"

    def get_mode(self) -> str:
        """Return the current mode of the model service."""
        return self.mode
