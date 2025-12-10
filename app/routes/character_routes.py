from flask import Blueprint, request, abort, make_response
from ..db import db
from ..models.character import Character
from ..models.greeting import Greeting
from sqlalchemy import func, union, except_
from google import genai
import json

bp = Blueprint("characters", __name__, url_prefix="/characters")

client = genai.Client()

GREETING_PROMPT = """
You are a system that generates greeting suggestions for an NPC character for a role-playing game based on structured input.

RESPONSE FORMAT RULES (follow these exactly):
1. You must respond with JSON only.
2. The JSON must be a single object with exactly one key: "greetings".
3. The value of "greetings" must be an array containing exactly 10 strings.
4. Each string must be a unique greeting suggestion.
5. Do not include any text before or after the JSON object.
6. Do not include comments, explanations, apologies, or descriptions.
7. Your response must be valid JSON that can be parsed without modification.

EXAMPLES (learn the pattern exactly):

Request: {{"name": "Liora Maplewind", "age": 14, "occupation": "Aspiring Pokémon Ranger", "personality": "Energetic, compassionate, and endlessly curious."}}
Response:
{{"greetings": [
    "Hi there! Want to explore the woods with me? I heard rare Pokémon live nearby!",
    "Oh! Let me help you—are your Pokémon hurt? I always carry supplies!",
    "Wow, your partner looks amazing! Mind if I sketch them in my journal?"
]}}

Request: {{"name": "Darren Valenshard", "age": 27, "occupation": "Crystalbound Knight", "personality": "Stoic, honorable, and introspective."}}
Response:
{{"greetings": [
    "Stay vigilant—these lands are not as peaceful as they appear.",
    "Traveler, may the crystals guide your path. What brings you here?",
    "If you seek strength, I can offer training… though my methods are not easy."
]}}

NOW COMPLETE THE FOLLOWING:

Request: {{"name": "{name}", "age": "{age}", "occupation": "{occupation}", "personality": "{personality}"}}
Response:
"""

@bp.post("")
def create_character():

    request_body = request.get_json()
    try:
        new_character = Character.from_dict(request_body)
        db.session.add(new_character)
        db.session.commit()

        return new_character.to_dict(), 201

    except KeyError as e:
        abort(make_response({"message": f"missing required value: {e}"}, 400))


@bp.get("")
def get_characters():
    character_query = db.select(Character)

    characters = db.session.scalars(character_query)
    response = [character.to_dict() for character in characters]

    return response


@bp.get("/<char_id>")
def get_character(char_id):
    character = validate_model(Character, char_id)
    return character.to_dict()


@bp.get("/<char_id>/greetings")
def get_greetings(char_id):
    character = validate_model(Character, char_id)

    response = [greeting.to_dict() for greeting in character.greetings]

    return response


@bp.post("/<char_id>/generate")
def add_greetings(char_id):
    character_obj = validate_model(Character, char_id)

    if character_obj.greetings:
        return {"message": f"Greetings already generated for {character_obj.name} "}, 201

    greetings = generate_greetings(character_obj)

    new_greetings = []

    for greeting in greetings:
        new_greeting = Greeting(
            greeting_text=greeting,
            character=character_obj
        )
        new_greetings.append(new_greeting)

    db.session.add_all(new_greetings)
    db.session.commit()

    return {"message": f"Greetings successfully added to {character_obj.name}"}, 201


def generate_greetings(character):
    input_message = GREETING_PROMPT.format(
        name=character.name,
        age=character.age,
        occupation=character.occupation,
        personality=character.personality
    )
    # print(input_message)
    # input_message = "How are you?"
    response = client.models.generate_content(
        model="gemini-2.5-flash", contents=input_message
    )

    # print(response.text)

    try:
        result = json.loads(response.text)
    except json.decoder.JSONDecodeError:
        return []

    return result["greetings"]


def validate_model(cls, id):
    try:
        id = int(id)
    except:
        response = {"message": f"{cls.__name__} {id} invalid"}
        abort(make_response(response, 400))

    query = db.select(cls).where(cls.id == id)
    model = db.session.scalar(query)
    if model:
        return model

    response = {"message": f"{cls.__name__} {id} not found"}
    abort(make_response(response, 404))
