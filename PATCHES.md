# Manual Library Patches Applied

This project required several manual patches to `transformers` and `TTS` libraries to work correctly with Python 3.12 and newer PyTorch versions. If you reinstall dependencies or upgrade packages, you may need to re-apply these patches.

## 1. `transformers/utils/import_utils.py`
- Added `is_torch_greater_or_equal` function.
- Added `is_torchcodec_available` function (returning False).
- Ensured `is_torch_available` is robust.

## 2. `transformers/pytorch_utils.py`
- Added `isin_mps_friendly` function (mapped to `torch.isin`).

## 3. `transformers/generation/utils.py`
- Modified `_validate_model_class` to bypass strict checks that fail with older model architectures like XTTS.
- Added a check for `generation_config is None` to prevent crashes.

## 4. `TTS/tts/layers/xtts/gpt_inference.py`
- Added `prepare_inputs_for_generation` method to `GPT2InferenceModel` class.
  ```python
  def prepare_inputs_for_generation(self, input_ids, past_key_values=None, **kwargs):
      if past_key_values:
          input_ids = input_ids[:, -1:]
      return {"input_ids": input_ids, "past_key_values": past_key_values, "use_cache": kwargs.get("use_cache"), "attention_mask": kwargs.get("attention_mask")}
  ```

## 5. `clone.py`
- Includes automatic injection of FFmpeg paths to `os.environ["PATH"]` and `os.add_dll_directory` to ensure audio processing works on Windows.
