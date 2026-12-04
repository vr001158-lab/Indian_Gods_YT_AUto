# src/script/generator.py
# Phase 2D — Script Generator Module
# Converts content briefs into production scripts.

import json
import re
import time
import unicodedata
from pathlib import Path
from src.script.schemas import validate_brief_input, validate_script_output

# ── Pre-built scripts for known deity topics ──────────────────────────────────
_DEITY_SCRIPTS = {
    "shiva": {
        "title": "Secrets of Shiva's Snake: The Mastery Over Ego and Poison",
        "duration_seconds": 360,
        "narration": (
            "Welcome to Divine Dharshanam Daily. Today, we stand on the silent, wind-swept heights of Mount Kailash. "
            "Here, in the absolute quiet of the cosmic mountains, Lord Shiva sits in deep, eternal meditation. "
            "Yet, if you look closely at the supreme yogi, your eyes are immediately drawn to an unexpected sight. "
            "Around his neck, where other gods might wear gold and pearls, coils a massive, deadly cobra—the serpent Vasuki. "
            "This striking contrast raises a profound mystery. Why does the Lord of Peace adorn himself with the symbol of death and fear? "
            "To understand how the serpent came to reside around Shiva's neck, we must journey back to the dawn of time, "
            "to the epochal event known as the Samudra Manthan—the churning of the cosmic ocean. "
            "The Devas and the Asuras, seeking the nectar of immortality, agreed to churn the vast milk ocean. "
            "They used the massive Mount Mandara as the churning rod and the serpent king, Vasuki, as the churning rope. "
            "But as the ocean was churned, before the sweet nectar could emerge, the ocean began to bubble with a terrifying, dark blue vapor. "
            "It was Halahala—the ultimate cosmic poison, capable of destroying all creation. "
            "With absolute composure, Shiva stepped forward. He gathered the lethal, burning Halahala poison into his hands and calmly drank it to save the cosmos. "
            "But as the poison slid down his throat, Goddess Parvati, witnessing the threat to her husband, placed her hand firmly on Shiva's throat to prevent the poison from descending. "
            "The poison stayed locked in Shiva's neck, turning it a deep, radiant blue. "
            "Seeing Shiva's immense sacrifice, the serpent Vasuki offered himself to wrap around Shiva's neck, acting as a cool binding to soothe the burning sensation of the poison. "
            "In Hindu symbolism, the snake Vasuki represents three things: the ego, worldly desires, and the toxic poisons of the mind—anger, jealousy, and greed. "
            "By wearing the serpent around his neck, Shiva demonstrates that he does not run away from these forces. Instead, he conquers them. "
            "As we close our dharshanam today, let us carry this wisdom into our modern lives. "
            "Rather than letting this poison seep into your mind and ruin your peace, emulate Shiva. "
            "Stand firm, breathe deeply, and master your reactions. You have the power to transform your obstacles into ornaments. "
            "Thank you for joining us on Divine Dharshanam Daily. May the peace of Kailash be with you always. Om Namah Shivaya."
        ),
        "scene_scripts": [
            {
                "scene": 1,
                "duration_seconds": 60,
                "visual_reference": "Serene cinematic close-up of Lord Shiva in deep meditation on Mount Kailash with a coiled cobra around his neck.",
                "voice_text": (
                    "Why does Lord Shiva wear a deadly, poisonous cobra around his neck instead of gold and pearls? "
                    "This striking image holds a profound cosmic mystery about mastering fear, ego, and life's deepest obstacles."
                ),
                "emotion": "Serene and mysterious"
            },
            {
                "scene": 2,
                "duration_seconds": 90,
                "visual_reference": "Churning of the milk ocean with gods and demons pulling the giant snake Vasuki around Mount Mandara.",
                "voice_text": (
                    "Welcome to Divine Dharshanam Daily. Today, we investigate the sacred story of Lord Shiva and the serpent Vasuki. "
                    "To understand how the serpent came to reside around Shiva's neck, we must journey back to the dawn of time, "
                    "to the epochal event known as the Samudra Manthan—the churning of the cosmic ocean. "
                    "The Devas and Asuras used Mount Mandara and serpent king Vasuki to churn the milk ocean for nectar, "
                    "but before nectar emerged, a dark, terrifying vapor bubbled up—Halahala, the ultimate cosmic poison."
                ),
                "emotion": "Dramatic and intense"
            },
            {
                "scene": 3,
                "duration_seconds": 90,
                "visual_reference": "Shiva drinking the blue poison from a clay cup while Parvati touches his neck, turning it blue.",
                "voice_text": (
                    "With absolute composure, Shiva stepped forward. He gathered the lethal, burning Halahala poison into his hands and calmly drank it to save the cosmos. "
                    "But as the poison slid down his throat, Goddess Parvati, witnessing the threat to her husband, placed her hand firmly on Shiva's throat to prevent the poison from descending into his stomach. "
                    "The poison stayed locked in Shiva's neck, turning it a deep, radiant blue. "
                    "From that moment, Shiva became known as Neelkanth—the Blue-Throated Savior. "
                    "Seeing Shiva's immense sacrifice, the serpent Vasuki offered himself to wrap around Shiva's neck, acting as a cool binding to soothe the burning sensation of the poison. "
                    "Shiva accepted Vasuki's devotion, placing the serpent around his throat as a perpetual companion, showing that even the deadliest of creatures are welcome in the divine fold."
                ),
                "emotion": "Awe-inspiring and intense"
            },
            {
                "scene": 4,
                "duration_seconds": 60,
                "visual_reference": "Lord Shiva placing the cobra around his throat, the cobra bowing with respect, divine master of animals.",
                "voice_text": (
                    "What does this mean for us today? In Hindu symbolism, the snake Vasuki represents three things: the ego, worldly desires, and the toxic poisons of the mind—anger, jealousy, and greed. "
                    "By wearing the serpent around his neck, Shiva demonstrates that he does not run away from these forces. Instead, he conquers them. "
                    "He wears the snake as an ornament, meaning he has tamed it. The snake, once a source of terror, becomes a symbol of power and mental control. "
                    "Shiva's message is clear: do not let the poisons of the world enter your heart. Lock them in your throat, master them, and wear your challenges as decorations of your strength."
                ),
                "emotion": "Philosophical and peaceful"
            },
            {
                "scene": 5,
                "duration_seconds": 60,
                "visual_reference": "Modern individual meditating peacefully, double exposure with calm forest and temple carvings.",
                "voice_text": (
                    "As we close our dharshanam today, let us carry this wisdom into our modern lives. "
                    "Every day, we face toxic environments, criticism, and our own inner anxieties. "
                    "Rather than letting this poison seep into your mind and ruin your peace, emulate Shiva. "
                    "Stand firm, breathe deeply, and master your reactions. You have the power to transform your obstacles into ornaments. "
                    "Thank you for joining us on Divine Dharshanam Daily. May the peace of Kailash be with you always. Om Namah Shivaya."
                ),
                "emotion": "Reassuring and calm"
            }
        ],
        "retention_hooks": [
            "At 60s: Watch how Shiva resolves the deadly threat when even the gods flee in terror.",
            "At 150s: Discover the secret gesture Goddess Parvati made that saved Shiva's life.",
            "At 240s: What does the snake symbolize in your modern life? The answer changes everything."
        ],
        "shorts_scripts": [
            {
                "title": "Why Shiva wears a snake around his neck",
                "hook": "Why does Lord Shiva wear a deadly snake instead of gold?",
                "body": "It's Vasuki, the serpent king! During Samudra Manthan, when the toxic Halahala poison threatened the cosmos, Shiva drank it to save the universe. Vasuki coiled around Shiva's neck to cool the burning poison. Symbolically, the snake represents our ego and desires. By wrapping it around his neck, Shiva teaches us to master our toxic ego and wear our challenges as ornaments!"
            },
            {
                "title": "Why is Lord Shiva's neck blue?",
                "hook": "Do you know why Lord Shiva's neck is blue?",
                "body": "When the cosmic ocean was churned, it produced Halahala—a poison so lethal it could destroy all creation. Shiva drank it to save everyone, but Goddess Parvati stopped it in his throat by placing her hand there. The poison stayed locked in his neck, turning it blue, earning him the name Neelkanth! The serpent Vasuki then coiled around his throat to soothe the heat."
            },
            {
                "title": "The secret life lesson of Shiva's snake",
                "hook": "Shiva's snake hides a secret life-changing lesson!",
                "body": "The cobra Vasuki represents ego, anger, and toxic influences. Most people let toxic environments enter their heart and consume them, but Shiva locks the poison in his throat and wears the serpent as an ornament. The lesson? Don't let negativity penetrate your mind. Conquer your ego, control your reactions, and wear your struggles with pride!"
            }
        ]
    },
    "ganesha": {
        "title": "The Sacrifice of Ganesha: The Story of the Broken Tusk",
        "duration_seconds": 360,
        "narration": (
            "Welcome to Divine Dharshanam Daily. Today, we explore one of the most unique features of Lord Ganesha—his single broken tusk. "
            "Have you ever wondered why the Lord of Obstacles, who possesses absolute power, chooses to remain asymmetric? "
            "To understand this, we travel back to the hermitage of Sage Vyasa, who was preparing to write the greatest epic in history, the Mahabharata. "
            "Vyasa needed a scribe who could write at lightning speed without stopping, and Ganesha agreed, but on one condition: Vyasa must recite without a single pause. "
            "Vyasa countered with his own condition: Ganesha must understand the meaning of every verse before writing it down. "
            "As the writing began, the energy in the hermitage was intense. Vyasa recited complex verses, and Ganesha wrote them down with serene focus. "
            "But suddenly, under the sheer speed and power of the divine recitation, Ganesha's stylus snapped in half. "
            "Faced with the prospect of pausing and breaking his sacred vow, Ganesha did not hesitate. "
            "With a swift, decisive movement, he broke off his own right tusk, dipped it in ink, and continued writing without missing a single word. "
            "In Hindu tradition, this broken tusk—known as Ekadanta—represents the ultimate sacrifice of physical beauty for intellectual wisdom. "
            "It shows that to achieve something of monumental value, we must be willing to sacrifice our ego and physical pride. "
            "As we conclude today, remember Ganesha's lessons: maintain absolute focus, complete your duties without interruption, "
            "and do not let minor setbacks stop you from achieving your goals. Thank you for joining us. Om Gam Ganapataye Namaha."
        ),
        "scene_scripts": [
            {
                "scene": 1,
                "duration_seconds": 60,
                "visual_reference": "Close-up of Lord Ganesha's face, highlighting his single broken tusk and wise eyes.",
                "voice_text": (
                    "Welcome to Divine Dharshanam Daily. Today, we explore one of the most unique features of Lord Ganesha—his single broken tusk. "
                    "Have you ever wondered why the Lord of Obstacles, who possesses absolute power, chooses to remain asymmetric? "
                    "This is not a mere accident or design flaw. It is a symbol of a supreme sacrifice that contains a life-changing secret about focus, duty, and dedication."
                ),
                "emotion": "Warm and inspiring"
            },
            {
                "scene": 2,
                "duration_seconds": 90,
                "visual_reference": "Sage Vyasa reciting verses while Lord Ganesha writes them down on palm leaves.",
                "voice_text": (
                    "To understand this, we travel back to the hermitage of Sage Vyasa, who was preparing to write the greatest epic in history, the Mahabharata. "
                    "Vyasa needed a scribe who could write at lightning speed without stopping. Ganesha agreed, but on one condition: Vyasa must recite without a single pause. "
                    "Vyasa countered with his own condition: Ganesha must understand the meaning of every verse before writing it down. "
                    "This divine challenge set the stage for an extraordinary collaboration of intellect and focus."
                ),
                "emotion": "Engaging and educational"
            },
            {
                "scene": 3,
                "duration_seconds": 90,
                "visual_reference": "Ganesha's stylus breaking, and Ganesha instantly breaking his own tusk with a divine flash.",
                "voice_text": (
                    "As the writing began, the energy in the hermitage was intense. Vyasa recited complex verses, and Ganesha wrote them down with serene focus. "
                    "But suddenly, under the sheer speed and power of the divine recitation, Ganesha's stylus snapped in half. "
                    "Faced with the prospect of pausing and breaking his sacred vow, Ganesha did not hesitate for a second. "
                    "With a swift, decisive movement, he broke off his own right tusk, dipped it in ink, and continued writing without missing a single syllable."
                ),
                "emotion": "Dramatic and inspiring"
            },
            {
                "scene": 4,
                "duration_seconds": 60,
                "visual_reference": "Ganesha writing ancient scriptures on palm leaves using his broken tusk.",
                "voice_text": (
                    "In Hindu tradition, this broken tusk—known as Ekadanta—represents the ultimate sacrifice of physical beauty for intellectual wisdom. "
                    "Ganesha showed that no obstacle should prevent us from completing our duties. "
                    "By using his own tusk, Ganesha demonstrated that when tools fail, our inner resources and determination must take over."
                ),
                "emotion": "Philosophical and respectful"
            },
            {
                "scene": 5,
                "duration_seconds": 60,
                "visual_reference": "A modern student studying late at night under a warm desk lamp, books surrounding them.",
                "voice_text": (
                    "As we conclude today, let us carry Ganesha's wisdom into our daily lives. "
                    "When you face setbacks or lack the perfect tools to study, work, or create, do not make excuses. "
                    "Emulate Ganesha: maintain absolute focus, adapt to your circumstances, and make the necessary sacrifices to complete your duties. "
                    "Thank you for joining us on Divine Dharshanam Daily. May the wisdom of Ganesha remove all obstacles from your path."
                ),
                "emotion": "Motivational and peaceful"
            }
        ],
        "retention_hooks": [
            "At 60s: Discover the unusual agreement Ganesha made that almost stopped the Mahabharata from being written.",
            "At 150s: The exact second Ganesha's stylus broke and the shocking decision he made to keep writing.",
            "At 240s: What Ekadanta teaches us about dealing with broken tools and setbacks in our lives."
        ],
        "shorts_scripts": [
            {
                "title": "Why Ganesha has a broken tusk",
                "hook": "Why is Lord Ganesha's tusk broken? The reason is epic!",
                "body": "When Ganesha was writing the Mahabharata as Sage Vyasa recited it, he vowed never to stop writing. But suddenly, his stylus snapped! Rather than pause and break his vow, Ganesha broke his own tusk, dipped it in ink, and continued writing. This teaches us to complete our duties no matter what obstacle stands in our way!"
            },
            {
                "title": "The stylus snap that changed history",
                "hook": "This stylus snap almost stopped the Mahabharata!",
                "body": "Ganesha was writing the world's longest epic script when his pen broke. If he paused, the sacred recitation would end. Instantly, Ganesha broke off his right tusk to use as a pen. This asymmetry represents intellectual sacrifice over physical vanity, proving that wisdom is always more valuable than outward appearance."
            },
            {
                "title": "Dedication lessons from Ganesha",
                "hook": "Ganesha's broken tusk holds a life lesson for you!",
                "body": "When tools or plans break, most people give up. But Ganesha broke his own body to write the Mahabharata. It teaches us to adapt, make sacrifices, and never let temporary setbacks stop us from achieving our goals. Use what you have, stay focused, and remove your own obstacles!"
            }
        ]
    }
}


INDIC_SCRIPT_RANGES = {
    "hi-IN": {
        "name": "Devanagari (Hindi)",
        "pattern": r"[\u0900-\u097F]",
    },
    "te-IN": {
        "name": "Telugu",
        "pattern": r"[\u0C00-\u0C7F]",
    },
}

FOREIGN_INDIC_RANGES: dict[str, dict[str, list[tuple[int, int]]]] = {
    "te-IN": {
        "Odia": [(0x0B00, 0x0B7F)],
        "Devanagari": [(0x0900, 0x0963), (0x0966, 0x097F)],  # allows danda U+0964, double danda U+0965
        "Bengali": [(0x0980, 0x09FF)],
        "Gurmukhi": [(0x0A00, 0x0A7F)],
        "Gujarati": [(0x0A80, 0x0AFF)],
        "Tamil": [(0x0B80, 0x0BFF)],
        "Kannada": [(0x0C80, 0x0CFF)],
        "Malayalam": [(0x0D00, 0x0D7F)],
    },
    "hi-IN": {
        "Odia": [(0x0B00, 0x0B7F)],
        "Telugu": [(0x0C00, 0x0C7F)],
        "Bengali": [(0x0980, 0x09FF)],
        "Gurmukhi": [(0x0A00, 0x0A7F)],
        "Gujarati": [(0x0A80, 0x0AFF)],
        "Tamil": [(0x0B80, 0x0BFF)],
        "Kannada": [(0x0C80, 0x0CFF)],
        "Malayalam": [(0x0D00, 0x0D7F)],
    },
}


def validate_text_language_integrity(
    text: str,
    language_code: str,
    field_name: str = "text",
    min_indic_ratio: float = 0.50,
) -> tuple[bool, str]:
    """
    Validates that a text string is genuinely in the specified Indic script.
    - Ensures non-empty content.
    - Requires native script characters for hi-IN (Devanagari) or te-IN (Telugu).
    - Checks for and strictly rejects foreign Indic script characters (e.g. Odia U+0B00-U+0B7F,
      Devanagari letters in Telugu, etc.), with permitted exceptions for Sanskrit danda U+0964/U+0965.
    - Requires that native script characters constitute at least min_indic_ratio (default 50%)
      of total alphabetic characters, safely tolerating legitimate proper names, numerals,
      URLs, and loanwords while blocking predominantly English or generic templates.
    - Safely passes non-Indic languages (e.g. en-US) without modification.
    """
    if language_code not in INDIC_SCRIPT_RANGES:
        return True, ""

    if not isinstance(text, str) or not text.strip():
        return False, f"Field '{field_name}' for language '{language_code}' is empty or not a valid string."

    # 1. Foreign Indic script character check (fail-closed on mixed/foreign Indic glyphs)
    foreign_rules = FOREIGN_INDIC_RANGES.get(language_code, {})
    if foreign_rules:
        for char in text:
            cp = ord(char)
            for script_title, ranges in foreign_rules.items():
                for start, end in ranges:
                    if start <= cp <= end:
                        return (
                            False,
                            f"Field '{field_name}' contains foreign Indic character '{char}' "
                            f"(U+{cp:04X}, script: {script_title}) not permitted in '{language_code}'.",
                        )

    config = INDIC_SCRIPT_RANGES[language_code]
    script_name = config["name"]
    pattern = config["pattern"]

    indic_chars = len(re.findall(pattern, text))
    latin_chars = len(re.findall(r"[a-zA-Z]", text))

    if indic_chars == 0:
        preview = text[:80].replace("\n", " ")
        return (
            False,
            f"Field '{field_name}' contains zero native {script_name} characters for locale '{language_code}'. "
            f"Got text preview: '{preview}'",
        )

    total_alpha = indic_chars + latin_chars
    if total_alpha > 0:
        ratio = indic_chars / total_alpha
        if ratio < min_indic_ratio:
            preview = text[:80].replace("\n", " ")
            return (
                False,
                f"Field '{field_name}' is predominantly non-{script_name} ({ratio:.1%} native script, "
                f"{indic_chars} Indic vs {latin_chars} Latin alphabetic characters). "
                f"Requires >= {min_indic_ratio:.0%}. Got text preview: '{preview}'",
            )

    return True, ""


def validate_script_language_integrity(
    script: dict,
    language_code: str | None,
) -> tuple[bool, str]:
    """
    Validates complete script data structure for target Indic language integrity.
    Examines:
      1. Overall narration text
      2. Every scene_scripts entry's voice_text
      3. shorts_scripts (body, hook) if present
      4. title
    Fails closed on missing fields, corrupted scene data, or predominantly English text.
    Non-Indic languages return (True, "").
    """
    if language_code not in INDIC_SCRIPT_RANGES:
        return True, ""

    if not isinstance(script, dict):
        return False, "Script data is not a valid dictionary."

    # 1. Validate Title
    title = script.get("title")
    if not isinstance(title, str) or not title.strip():
        return False, f"Script title for language '{language_code}' is missing or empty."
    if re.search(r"[a-zA-Z\u0900-\u097F\u0C00-\u0C7F]", title):
        ok, err = validate_text_language_integrity(title, language_code, field_name="title", min_indic_ratio=0.35)
        if not ok:
            return False, err

    # 2. Validate Narration
    narration = script.get("narration")
    ok, err = validate_text_language_integrity(narration, language_code, field_name="narration", min_indic_ratio=0.50)
    if not ok:
        return False, err

    # 3. Validate Scene Scripts
    scenes = script.get("scene_scripts")
    if not isinstance(scenes, list) or len(scenes) == 0:
        return False, f"Script has missing or empty 'scene_scripts' list for language '{language_code}'."

    for i, scene in enumerate(scenes):
        if not isinstance(scene, dict):
            return False, f"scene_scripts[{i}] is not a dictionary."
        voice_text = scene.get("voice_text")
        ok, err = validate_text_language_integrity(
            voice_text, language_code, field_name=f"scene_scripts[{i}].voice_text", min_indic_ratio=0.50
        )
        if not ok:
            return False, err

    # 4. Validate Shorts Scripts (if present)
    shorts = script.get("shorts_scripts")
    if isinstance(shorts, list) and len(shorts) > 0:
        for i, short in enumerate(shorts):
            if isinstance(short, dict):
                body = short.get("body")
                if body:
                    ok, err = validate_text_language_integrity(
                        body, language_code, field_name=f"shorts_scripts[{i}].body", min_indic_ratio=0.50
                    )
                    if not ok:
                        return False, err

    return True, ""


def _generate_fallback_script(brief: dict, language_code: str | None = None) -> dict:
    """
    Generates a 5-8 minute detailed script dynamically from the custom content brief.
    All narration and scene voice texts are fully derived from the primary title, hook,
    audience, visual plan, and script structure in the brief.

    For Indic languages (hi-IN, te-IN) this function MUST NOT be called — the Gemini
    provider's offline Indic templates must be used instead.  If called with an Indic
    language code, raises ValueError immediately so the caller can route correctly.
    """
    if language_code in ("hi-IN", "te-IN"):
        raise ValueError(
            f"_generate_fallback_script called with Indic language '{language_code}'. "
            "English fallback scripts are not permitted for Hindi or Telugu. "
            "Use generate_script_with_gemini() (with allow_fallback=True) instead."
        )
    title = brief["primary_title"]
    hook_text = brief["hook"]
    visual_scenes = brief["visual_plan"]
    structure = brief["script_structure"]

    scene_scripts = []
    total_duration = 0
    narration_parts = []

    for i, scene in enumerate(visual_scenes):
        scene_num = scene["scene_number"]
        # Standardize duration (e.g. 60s-90s per scene to achieve 5-8 minutes total)
        # If visual brief specifies short scenes, scale them to make a long video
        duration = max(75, scene["duration_seconds"] * 4)
        total_duration += duration

        # Formulate voice text based on structure acts or descriptions
        if i == 0:
            voice_text = (
                f"{hook_text} "
                f"Welcome to Divine Dharshanam Daily. Today, we investigate the profound mystery of {title}. "
                f"Let us focus on this visual representation: {scene['description']}"
            )
            emotion = "Serene and mysterious"
        elif i == len(visual_scenes) - 1:
            voice_text = (
                f"As we conclude our dharshanam today, let us reflect on this ultimate teaching. "
                f"The lessons behind {title} guide us to live with greater awareness, compassion, and strength. "
                f"Thank you for joining us. May peace and blessings be with you always."
            )
            emotion = "Peaceful and reassuring"
        else:
            # Middle acts
            act_key = f"act_{i+1}_explanation" if i == 1 else "act_3_message"
            structure_desc = structure.get(act_key, structure.get("act_2_explanation", scene["description"]))
            voice_text = (
                f"Moving deeper into the story, we explore the scriptural significance. "
                f"{structure_desc} "
                f"We see this beautifully illustrated: {scene['description']} "
                f"This transition invites us to look past the surface and connect with the cosmic symbolism."
            )
            emotion = "Engaging and philosophical"

        narration_parts.append(voice_text)

        scene_scripts.append({
            "scene":            scene_num,
            "duration_seconds": duration,
            "visual_reference": scene["description"],
            "voice_text":       voice_text,
            "emotion":          emotion
        })

    # Generate 3 shorts scripts based on shorts hooks
    shorts_scripts = []
    for i, hook in enumerate(brief.get("shorts_hooks", ["Untold mystery!"])):
        if i >= 3:
            break
        shorts_scripts.append({
            "title": f"Shorts Option {i+1} - {title[:30]}",
            "hook":  hook,
            "body":  f"{hook} In this video, we explore the sacred history and symbolism. {title} teaches us deep spiritual lessons about life, duty, and devotion. Like this video and subscribe for more daily devotional wisdom!"
        })

    # Fill up to 3 if brief has fewer hooks
    while len(shorts_scripts) < 3:
        shorts_scripts.append({
            "title": f"Shorts Option {len(shorts_scripts)+1} - {title[:30]}",
            "hook":  f"Discover the secrets of {title}!",
            "body":  f"Explore the ancient truth of {title}. A quick spiritual reminder of the divine mysteries. Stay tuned for more daily dharshanam."
        })

    # Formulate 3 retention hooks
    retention_hooks = [
        f"At 60s: Discover the hidden context of {title} that most people ignore.",
        f"At 120s: The critical turning point in this story that reveals the deity's ultimate nature.",
        f"At 200s: How you can apply this sacred lesson to resolve conflicts in your daily life."
    ]

    return {
        "title":            title,
        "duration_seconds": total_duration,
        "narration":        " ".join(narration_parts),
        "scene_scripts":    scene_scripts,
        "retention_hooks":  retention_hooks,
        "shorts_scripts":   shorts_scripts
    }


# Specific subjects: Deities, Avatars, Mythological Figures, Exclusive Items/Weapons, Distinct Rituals
SPECIFIC_SUBJECT_GROUPS: list[set[str]] = [
    # Vishnu, Vamana, Mahabali, and Avatars
    {"vamana", "वामन", "వామన"},
    {"mahabali", "bali", "महाबली", "बली", "మహాబలి", "బలి"},
    {"trivikrama", "त्रिविक्रम", "త్రివిక్రమ"},
    {"vishnu", "narayana", "narayan", "dashavatar", "विष्णु", "नारायण", "दशावतार", "విష్ణు", "విష్ణువు", "నారాయణ", "దశావతార"},
    {"varaha", "boar", "वराह", "వరాహ"},
    {"bhudevi", "earth", "भूदेवी", "భూదేవి"},
    {"narasimha", "narasingh", "नरसिंह", "నరసింహ", "నరసింహస్వామి"},
    {"prahlada", "prahalad", "प्रह्लाद", "ప్రహ్లాద"},
    {"matsya", "fish", "मत्स्य", "మత్స్య"},
    {"kurma", "tortoise", "कूर्म", "కూర్మ"},
    {"parashurama", "परशुराम", "పరశురామ"},
    {"kalki", "कल्कि", "కల్కి"},
    {"gajendra", "gajendra moksha", "गजेंद्र", "గజేంద్ర", "మోక్షం"},
    {"mohini", "मोहिनी", "మోహిని"},
    {"vaikuntha", "वैकुंठ", "వైకుంఠ"},

    # Shiva, Vasuki, and Attributes
    {"shiva", "shiv", "mahadev", "bholenath", "rudra", "mahakal", "शिव", "महादेव", "भोलेनाथ", "रुद्र", "महाकाल", "శివ", "శివుడు", "మహాదేవుడు"},
    {"vasuki", "snake", "serpent", "cobra", "naga", "नाग", "सर्प", "वासुकी", "వాసుకి", "సర్పం", "పాము"},
    {"halahala", "poison", "हलाहल", "विष", "హాలాహలం", "విషం", "నీలకంఠ", "नीलकंठ", "neelkanth"},
    {"rudraksha", "रुद्राक्ष", "రుద్రాక్ష"},
    {"trishul", "त्रिशूल", "త్రిశూలం"},
    {"kailash", "कैलाश", "కైలాస"},
    {"nataraja", "tandava", "नटराज", "तांडव", "నటరాజ", "నటరాజు", "తాండవ", "ఆనంద తాండవం"},
    {"somnath", "jyotirlinga", "सोमनाथ", "ज्योतिर्लिंग", "సోమనాథ్", "సోమనాథ", "జ్యోతిర్లింగ"},
    {"kedarnath", "केदारनाथ", "కేదార్‌నాథ్", "కేదారనాథ్", "కేదారనాథ", "కేదార్నాథ్", "కేదారనాథుని", "కేదారనాథుడి", "కేదారక్షేత్రం", "కేదారేశ్వర", "కేదారేశ్వరుడు"},
    {"bhim shila", "bhima shila", "bheema shila", "bhimashila", "bhim rock", "भीम शिला", "भीमशिला", "భీమ్ శిల", "భీమ శిల", "భీమశిల"},
    {"damru", "डमरू", "డమరుకం", "డమరు", "డమరుక"},
    {"ganga", "ganges", "गंगा", "గంగ"},
    {"bhasma", "vibhuti", "sacred ash", "भस्म", "विभूति", "భస్మ", "భస్మం", "విభూతి"},
    {"ardhanarishvara", "ardhanareeswara", "half man", "अर्धनारीश्वर", "అర్ధనారీశ్వర", "అర్ధనారీశ్వరుడు"},
    {"markandeya", "kalantaka", "mrityunjaya", "defeated death", "death", "मार्कंडेय", "मृत्युंजय", "मृत्यु", "మార్కండేయ", "మార్కండేయుడు", "మార్కండేయ మహర్షి", "కాలాంతక", "మృత్యుంజయ", "మృత్యువు", "మృత్యువునే"},
    {"crescent moon", "crescent", "chandrashekhara", "moon", "चंद्रशेखर", "चंद्र", "చంద్రశేఖర", "చంద్ర", "చంద్రుడు", "నెలవంక"},

    # Ganesha
    {"ganesha", "ganesh", "vinayaka", "ganapati", "gajanana", "morya", "गणेश", "गणपति", "विनायक", "गजानन", "గణపతి", "వినాయక", "వినాయకుడు", "గణేశ"},
    {"tusk", "broken tusk", "ekdanta", "ekadanta", "एकदंत", "दंत", "ఏకదంత", "దంతం"},
    {"modak", "durva", "मोदक", "दूर्वा", "మోదకం", "దూర్వ", "గరిక"},
    {"mushak", "mouse", "मूषक", "మూషిక"},

    # Hanuman
    {"hanuman", "bajrangbali", "maruti", "anjaneya", "sanjeevani", "dronagiri", "panchamukhi", "jambavan", "हनुमान", "बजरंगबली", "मारुति", "आंजनेय", "संजीवनी", "द्रोणागिरि", "पंचमुखी", "जामवंत", "సంజీవని", "హనుమాన్", "హనుమంతుడు", "ఆంజనేయ", "ద్రోణగిరి", "పంచముఖ", "పంచముఖి", "జాంబవంతుడు"},

    # Krishna & Rama
    {"krishna", "gopala", "kanha", "govinda", "flute", "कृष्ण", "गोपाल", "कान्हा", "बांसुरी", "కృష్ణ", "కృష్ణుడు", "గోపాల", "గోవింద", "మురళి"},
    {"ram", "rama", "ramachandra", "ayodhya", "sita", "राम", "श्रीराम", "अयोध्या", "सीता", "రామ", "రాముడు", "శ్రీరామ", "అయోధ్య", "సీత"},

    # Ramayana Characters & Episodes
    {"golden deer", "deer", "maricha", "mareecha", "swarna mriga", "swarnamriga", "maya ledi", "మాయా లేడి", "మాయాలేడి", "బంగారు లేడి", "బంగారులేడి", "హరిణం", "మారీచుడు", "మారీచ", "मारीच", "स्वर्ण मृग", "स्वर्णमृग", "सोने का हिरण", "मायावी हिरण", "मृग"},
    {"jatayu", "जटायु", "జటాయు", "జటాయువు"},
    {"shabari", "shabri", "sabari", "शबरी", "శబరి"},
    {"kevat", "केवट", "కేవట్", "కేవటుడు", "గుహుడు"},
    {"ram setu", "setu", "रामसेतु", "सेतु", "రామసేతు", "సేతు"},
    {"ravana", "ravan", "रावण", "రావణ", "రావణుడు", "లంక", "लंका", "lanka"},
    {"exile", "vanavas", "vanavasa", "fourteen years", "वनवास", "వనవాసం", "పద్నాలుగేళ్ల"},

    # Devi / Goddesses
    {"lakshmi", "laxmi", "mahalakshmi", "ashta lakshmi", "wealth", "लक्ष्मी", "महालक्ष्मी", "లక్ష్మి", "లక్ష్మీ", "మహాలక్ష్మి", "అష్టలక్ష్మి", "అష్ట లక్ష్మి"},
    {"parvati", "parvathi", "gauri", "durga", "shakti", "kali", "sati", "annapurna", "mahishasura", "पार्वती", "गौरी", "दुर्गा", "शक्ति", "काली", "महिषासुर", "పార్వతి", "పార్వతీ", "గౌరి", "దుర్గ", "శక్తి", "కాళి", "కాళీ", "సతీదేవి", "శక్తిపీఠ", "అన్నపూర్ణ", "మహిషాసుర"},
    {"saraswati", "veena", "सरस्वती", "वीणा", "సరస్వతి", "వీణ", "వీణా"},

    # South Indian Deities
    {"subramanya", "murugan", "kartikeya", "skanda", "vel", "soorasamharam", "palani", "सुब्रह्मण्य", "कार्तिकेय", "మురుగన్", "సుబ్రహ్మణ్య", "కార్తికేయ", "కార్తికేయుడు", "కుమారస్వామి", "శూరసంహారం", "పళని"},
    {"ayyappa", "sabarimala", "manikanta", "manikandan", "tigress", "tiger", "makara jyothi", "vratam", "अय्यप्पा", "सबरीमाला", "मणिकंठ", "మణికంఠ", "అయ్యప్ప", "శబరిమల", "పులి", "పులిపాలు", "మకర జ్యోతి", "మకరజ్యోతి"},
    {"venkateswara", "balaji", "tirupati", "tirumala", "7kondala", "srinivasa", "padmavathi", "padmavati", "laddu", "वेंकटेश्वर", "बालाजी", "तिरुपति", "श्रीनिवास", "पद्मावती", "వేంకటేశ్వర", "బాలాజీ", "తిరుపతి", "తిరుమల", "ఏడుకొండల", "శ్రీనివాస", "శ్రీనివాసుడు", "పద్మావతి", "పద్మావతీ", "లడ్డు"},

    # Other Vedic & Mythological Deities
    {"brahma", "creator", "bhrigu", "ब्रह्मा", "బ్రహ్మ", "బ్రహ్మదేవుడు", "బ్రహ్మదేవుని"},
    {"surya", "suryadev", "sun", "chariot", "horses", "सूर्य", "సూర్య", "సూర్యుడు", "సూర్యదేవుడు", "సూర్యదేవుని"},
    {"yamraj", "yama", "yamadharma", "यमराज", "यम", "యమ", "యముడు", "యముని", "యమధర్మరాజు"},
    {"dhanvantari", "amrita", "nectar", "धन्वंतरि", "अमृत", "ధన్వంతరి", "ధన్వంతరీ", "అమృతం"},
    {"kubera", "kuber", "treasurer", "कुबेर", "కుబేర", "కుబేరుడు", "కుబేరుని"},
    {"garuda", "garutmanta", "गरुड़", "గరుడ", "గరుత్మంతుడు", "గరుత్మంతుని", "గరుడుడు"},
    {"kalabhairava", "bhairava", "kashi", "varanasi", "कालभैरव", "भैरव", "काशी", "కాలభైరవ", "కాలభైరవుడు", "భైరవ", "కాశీ", "వారణాసి"},
    {"dattatreya", "datta", "दत्तात्रेय", "దత్తాత్రేయ", "దత్తాత్రేయుడు"},
    {"jagannath", "jagannatha", "puri", "जगन्नाथ", "पुरी", "జగన్నాథ", "జగన్నాథుడు", "పూరీ"},

    # Krishna Specific Episodes & Attributes
    {"raas leela", "ras leela", "raas", "ras", "రాసలీల", "రాసలీలల", "గోపికలు", "గోపికల", "గోపిక", "रासलीला", "रास", "गोपिका", "गोपियों"},
    {"sudarshana", "sudarshan", "chakra", "सुदर्शन", "चक्र", "సుదర్శన", "సుదర్శన చక్రం", "సుదర్శనచక్రం"},
    {"makhan", "butter", "माखन", "వెన్న", "వెన్నదొంగ"},
    {"kaliya", "kalinga", "कालिया", "కాళియ", "కాళీయ", "కాళింగ"},
    {"vishwaroopam", "vishvarupa", "cosmic form", "विश्वरूप", "విశ్వరూపం", "విశ్వరూప"},
    {"sudama", "kuchela", "सुदामा", "సుదామ", "సుదాముడు", "కుచేలుడు", "కుచేల"},
    {"peacock feather", "morpankh", "feather", "मोरपंख", "నెమలిపింఛం", "పింఛం"},
    {"draupadi", "panchali", "द्रौपदी", "ద్రౌపది", "పాంచాలి"},

    # Sacred Practices & Ritual Items (Specific)
    {"aarti", "arti", "आरती", "హారతి"},
    {"bell", "bells", "घंटी", "గంట"},
    {"gayatri", "गायत्री", "గాయత్రి", "గాయత్రీ"},
    {"pradakshina", "circumambulation", "प्रदक्षिणा", "ప్రదక్షిణ", "ప్రదక్షిణలు"},
    {"coconut", "coconuts", "नारियल", "కొబ్బరికాయ", "కొబ్బరి"},
    {"sri yantra", "shree yantra", "yantra", "श्रीयंत्र", "यंत्र", "శ్రీయంత్రం", "శ్రీచక్రం", "యంత్రం"},
    {"108", "one hundred eight", "ఒక వంద ఎనిమిది", "నూట ఎనిమిది"},
    {"lamp", "lamps", "diya", "deepam", "दीप", "दीपक", "దీపం", "దీపాలు"},
    {"tulsi", "vrinda", "तुलसी", "తులసి"},
    {"conch", "shankh", "shankha", "शंख", "శంఖం", "శంఖము"},
]

# Broad / Generic shared concepts that may appear across any deity or devotional story.
# A match in this list ALONE is NOT sufficient to pass the early safety gate.
GENERIC_CONCEPT_GROUPS: list[set[str]] = [
    {"avatar", "avatars", "incarnation", "अवतार", "अवतारा", "అవతార", "అవతారం", "అవతారాలు"},
    {"three", "तीन", "మూడు"},
    {"seven", "सात", "ఏడు"},
    {"nine", "नौ", "తొమ్మిది"},
    {"ten", "दस", "పది"},
    {"steps", "strides", "pagon", "pag", "पग", "पगों", "कदम", "అడుగులు", "అడుగుల", "పాదాలు"},
    {"temple", "temples", "mandir", "मंदिर", "గుడి", "దేవాలయం"},
    {"dharma", "धर्म", "ధర్మం"},
    {"story", "tale", "katha", "history", "कथा", "कहानी", "इतिहास", "కథ", "చరిత్ర"},
    {"secret", "secrets", "mystery", "mysteries", "रहस्य", "రహస్యం", "రహస్యాలు"},
    {"lesson", "lessons", "teaching", "teachings", "शिक्षा", "పాఠం"},
    {"samudra", "ocean", "समुद्र", "సముద్ర"},
    {"manthan", "churning", "मंथन", "మథనం"},
]


def check_title_topic_semantic_alignment(
    canonical_topic: str,
    script_title: str,
    deity_hint: str = "",
) -> tuple[bool, str]:
    """
    Validates that a generated script title is semantically aligned with the selected topic.
    Supports English, Hindi (Devanagari), and Telugu cross-lingual validation while
    strictly preserving safety gate enforcement (unrelated titles are rejected).
    """
    STOP = {"a", "an", "the", "of", "in", "on", "at", "to", "and", "or", "for", "is", "it", "its", "why", "how", "what", "does"}

    def _tokenize(text: str) -> set[str]:
        # Strip invisible formatting controls (ZWNJ \u200c, ZWJ \u200d) without splitting Indic words
        text_clean = text.replace("\u200c", "").replace("\u200d", "")
        # Preserve Unicode letters (L), combining marks (M), and numbers (N) while stripping punctuation/symbols
        cleaned = "".join(
            ch if not unicodedata.category(ch).startswith(("P", "S", "Z", "C")) else " "
            for ch in text_clean
        )
        return {w for w in cleaned.lower().split() if w not in STOP and len(w) >= 2}

    canon_words = _tokenize(canonical_topic)
    title_words = _tokenize(script_title)

    # All generic words collected from generic concept groups
    all_generic_words = set().union(*GENERIC_CONCEPT_GROUPS) | STOP

    # 1. Direct lexical token overlap (must contain at least one specific, non-generic word)
    direct_overlap = canon_words & title_words
    specific_direct_overlap = {w for w in direct_overlap if w not in all_generic_words}
    if len(specific_direct_overlap) > 0:
        return True, f"Direct specific keyword overlap: {specific_direct_overlap}"

    canon_text = canonical_topic.lower().replace("\u200c", "").replace("\u200d", "")
    title_text = script_title.lower().replace("\u200c", "").replace("\u200d", "")

    def _match_kw(kw: str, words: set[str], text: str) -> bool:
        norm_kw = kw.lower().replace("\u200c", "").replace("\u200d", "")
        if any(ord(c) > 127 for c in norm_kw):
            return norm_kw in words or norm_kw in text
        return norm_kw in words or (" " in norm_kw and norm_kw in text)

    # 2. Specific subject / entity group overlap
    canon_subjects = [g for g in SPECIFIC_SUBJECT_GROUPS if any(_match_kw(kw, canon_words, canon_text) for kw in g)]
    title_subjects = [g for g in SPECIFIC_SUBJECT_GROUPS if any(_match_kw(kw, title_words, title_text) for kw in g)]
    matched_specific = [g for g in canon_subjects if g in title_subjects]

    if len(matched_specific) > 0:
        return True, f"Specific subject/entity matched across {len(matched_specific)} group(s)"

    # If canonical topic and title both specify different, non-overlapping specific subjects,
    # reject immediately even if they map to the same high-level deity.
    if len(canon_subjects) > 0 and len(title_subjects) > 0 and len(matched_specific) == 0:
        sample_c = sorted(list(canon_subjects[0]))[0]
        sample_t = sorted(list(title_subjects[0]))[0]
        return False, (
            f"Rejected: Conflicting story subjects — canonical topic is about '{sample_c}', "
            f"but script title is about '{sample_t}'."
        )

    # 3. Known deity resolution alignment (only when neither has conflicting specific subjects)
    from src.assets.selector import resolve_deity
    c_deity = resolve_deity(canonical_topic, deity_hint="", default=None) or (
        resolve_deity(canonical_topic, deity_hint=deity_hint, default=None) if deity_hint else None
    )
    t_deity = resolve_deity(script_title, deity_hint="", default=None)
    if c_deity and t_deity and c_deity == t_deity:
        return True, f"Deity connection matched: '{c_deity}'"

    # 4. Check if only broad generic concepts matched without specific entity/deity alignment
    matched_generic: list[set[str]] = []
    for group in GENERIC_CONCEPT_GROUPS:
        has_canon = any(kw in canon_words or (" " in kw and kw in canon_text) for kw in group)
        has_title = any(kw in title_words or (" " in kw and kw in title_text) for kw in group)
        if has_canon and has_title:
            matched_generic.append(group)

    if len(matched_generic) > 0:
        sample_concepts = [sorted(list(g))[0] for g in matched_generic]
        return False, (
            f"Rejected: Script title '{script_title}' shares only broad generic concept(s) {sample_concepts} "
            f"with topic '{canonical_topic}', but lacks a specific deity or story subject match."
        )

    return False, f"Script title '{script_title}' has no keyword or deity connection with selected topic '{canonical_topic}'"


def generate_script(brief: dict, language_code: str | None = None) -> dict:
    """
    Converts a content brief JSON into a structured production script.
    Supports Hindi ('hi-IN') and Telugu ('te-IN') generation via Google Gemini API
    with robust offline multilingual fallbacks.
    Fails closed if the content brief is invalid or lacks approved metadata.
    """
    ok, error_msg = validate_brief_input(brief)
    if not ok:
        raise ValueError(f"❌ Safety Gate Rejection: {error_msg}")

    meta = brief["approval_metadata"]
    topic = meta["selected_topic"]
    deity = meta.get("deity", "").lower()

    import os
    lang = (
        language_code
        or brief.get("language_code")
        or meta.get("language_code")
        or os.environ.get("LANGUAGE_CODE")
    )

    if lang in ("hi-IN", "te-IN"):
        # Exclusively routed through Gemini provider (with Indic offline template fallback).
        # Never fall through to the English _generate_fallback_script.
        from src.content.gemini_provider import generate_script_with_gemini
        ct = (brief.get("content_type") or "short").lower()
        script = generate_script_with_gemini(brief, language_code=lang, content_type=ct, allow_fallback=True)
    else:
        from src.content.brief_generator import is_blueprint_topic_matching

        if (
            deity in _DEITY_SCRIPTS
            and is_blueprint_topic_matching(topic, deity)
            and brief["primary_title"] == _DEITY_SCRIPTS[deity]["title"]
        ):
            script = _DEITY_SCRIPTS[deity]
        else:
            script = _generate_fallback_script(brief, language_code=lang)

    # ── Language integrity guard ─────────────────────────────────────────────
    # After generation, thoroughly verify the complete script data structure (narration,
    # all scene voice texts, shorts scripts, and title) is genuinely in the expected
    # Indic script and locale.
    if lang in ("hi-IN", "te-IN"):
        ok, integrity_err = validate_script_language_integrity(script, lang)
        if not ok:
            raise ValueError(
                f"❌ Language Integrity Failure: {integrity_err} "
                "This indicates the script contains invalid or predominantly non-native language content. "
                "Failing closed to prevent publishing unapproved or corrupted narration."
            )

    # Copy script to avoid modifying global dictionary, then inject approval_metadata & run_id
    script_data = dict(script)
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    script_data["run_id"] = f"run_{timestamp}"
    script_data["approval_metadata"] = dict(brief["approval_metadata"])
    if lang:
        script_data["approval_metadata"]["language_code"] = lang
        script_data["language_code"] = lang
    if brief.get("format"):
        script_data["format"] = brief["format"]
    if brief.get("content_type"):
        script_data["content_type"] = brief["content_type"]
    if brief.get("experiment_tag"):
        script_data["experiment_tag"] = brief["experiment_tag"]
    elif brief["approval_metadata"].get("experiment_tag"):
        script_data["experiment_tag"] = brief["approval_metadata"]["experiment_tag"]

    fmt = (brief.get("format") or script_data.get("format") or "").lower()
    if fmt == "old":
        from src.assets.selector import resolve_deity, build_deity_visual_timeline
        from src.assets.manifest import load_asset_manifest

        meta = script_data.get("approval_metadata") or brief.get("approval_metadata") or {}
        topic = meta.get("selected_topic") or script_data.get("title") or brief.get("primary_title") or ""
        deity_key = resolve_deity(topic)

        content_type = (brief.get("content_type") or script_data.get("content_type") or "short").lower()
        target_dur = float(brief.get("target_duration_seconds") or brief.get("duration_seconds") or script_data.get("duration_seconds") or 45.0)
        if content_type == "short" and (target_dur < 35.0 or target_dur >= 60.0):
            target_dur = 45.0

        manifest = load_asset_manifest()
        timeline_scenes = build_deity_visual_timeline(
            deity_key=deity_key,
            target_duration=target_dur,
            content_type=content_type,
            manifest=manifest,
        )

        old_scene_scripts = []
        for sc in timeline_scenes:
            old_scene_scripts.append({
                "scene": sc["scene"],
                "duration_seconds": int(round(sc["duration_seconds"])),
                "visual_reference": sc.get("visual_reference") or f"{deity_key.capitalize()} scene #{sc['scene']}",
                "voice_text": "",
                "emotion": "Devotional",
            })

        script_data["scene_scripts"] = old_scene_scripts
        script_data["duration_seconds"] = int(round(sum(s["duration_seconds"] for s in old_scene_scripts)))
        script_data["narration"] = f"Music-only devotional video for {script_data.get('title', deity_key)}"

    # Early Validation: Verify generated script title is semantically aligned with selected topic
    canonical_topic = meta.get("selected_topic", "")
    script_title = script_data.get("title", "")
    if canonical_topic and script_title:
        aligned, reason = check_title_topic_semantic_alignment(
            canonical_topic=canonical_topic,
            script_title=script_title,
            deity_hint=meta.get("deity", ""),
        )
        if not aligned:
            raise ValueError(f"❌ Early Safety Gate Rejection: {reason}")

    # Validate output schema
    ok_out, err_out = validate_script_output(script_data, content_type=script_data.get("content_type", "short"))
    if not ok_out:
        raise RuntimeError(f"❌ Internal Error: Generated script does not conform to schema: {err_out}")

    # Unified Pre-Voice Script QA Gate (Factuality, Language Integrity, Quality, Retention)
    if lang in ("hi-IN", "te-IN"):
        from src.script.script_qa_gate import run_pre_voice_script_qa
        approved, qa_rep, qa_errors = run_pre_voice_script_qa(
            script_data=script_data,
            canonical_topic=canonical_topic,
            deity_hint=meta.get("deity", ""),
            language_code=lang,
            content_type=script_data.get("content_type", "short"),
            fail_fast=True,
        )

    return script_data


def process_brief_file(
    brief_path: Path,
    output_dir: Path = Path("data/scripts"),
    language_code: str | None = None,
) -> Path:
    """
    Orchestrates the conversion of a content brief file into a production script.
    """
    if not brief_path.exists():
        raise FileNotFoundError(f"Content brief file not found: {brief_path}")

    try:
        brief = json.loads(brief_path.read_text(encoding="utf-8"))
    except Exception as e:
        raise ValueError(f"Failed to parse content brief JSON: {e}")

    script = generate_script(brief, language_code=language_code)

    # Persist script
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    output_dir.mkdir(parents=True, exist_ok=True)
    out_file = output_dir / f"script_{timestamp}.json"

    out_file.write_text(
        json.dumps(script, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )

    return out_file
