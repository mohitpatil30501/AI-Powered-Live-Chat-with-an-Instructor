db = db.getSiblingDB('ai_chat_db');

db.createCollection('settings');
db.createCollection('resources');

db.settings.insertOne({
    gemini_api_key: ""
});