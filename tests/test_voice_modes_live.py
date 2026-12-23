import json
import sys

from agents.script_writer import ScriptWriterAgent
from services.voice_config_service import VoiceConfigService

mode = VoiceConfigService.normalize(
    sys.argv[1] if len(sys.argv) > 1 else "dual"
)

research_notes = """
Python is a programming language.
Python supports object-oriented programming.
Classes define the structure of objects.
Objects are instances of classes.
Encapsulation combines data and methods.
Inheritance allows classes to reuse properties
and methods from another class.
"""

agent = ScriptWriterAgent()

script = agent.run(
    research_notes=research_notes,
    user_prompt="Explain Python programming fundamentals.",
    duration=1,
    language="en",
    voice_mode=mode
)

VoiceConfigService.validate_speakers(
    script["dialogue"],
    mode
)

print("\nVoice mode:", mode)
print("Expected speakers:", VoiceConfigService.get_speakers(mode))

print("\nGenerated script:")
print(json.dumps(script, indent=2, ensure_ascii=False))

print(f"\nPASS: {mode} script generation.")
