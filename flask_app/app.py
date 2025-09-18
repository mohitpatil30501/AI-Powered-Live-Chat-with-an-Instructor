import os
from flask import Flask, render_template, request, jsonify
from pymongo import MongoClient
from bson.objectid import ObjectId
import rag_pipeline
import threading

app = Flask(__name__)

# --- Database Configuration ---
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/ai_chat_db")
client = MongoClient(MONGO_URI)
db = client.get_default_database()

if "settings" not in db.list_collection_names(): db.create_collection("settings")
if "resources" not in db.list_collection_names(): db.create_collection("resources")

# --- Helper for Background Processing ---
def process_in_background(video_info, key, doc_id):
    try:
        message = rag_pipeline.process_new_videos([video_info], key)
        db.resources.update_one({"_id": doc_id}, {"$set": {"status": message}})
    except Exception as e:
        db.resources.update_one({"_id": doc_id}, {"$set": {"status": f"failed: {str(e)}"}})

# --- Routes ---
@app.route('/')
def chat_page():
    return render_template('chat.html')

@app.route('/settings')
def settings_page():
    settings = db.settings.find_one()
    key_is_set = bool(settings and settings.get('gemini_api_key'))
    return render_template('settings.html', api_key_set=key_is_set)

@app.route('/resources')
def resources_page():
    resources = list(db.resources.find())
    return render_template('resources.html', resources=resources)

# --- API Endpoints ---
@app.route('/api/chat', methods=['POST'])
def handle_chat():
    data = request.json
    user_question = data.get('question')
    if not user_question: return jsonify({"error": "Question is required."}), 400
    settings = db.settings.find_one()
    if not settings or not settings.get('gemini_api_key'):
        return jsonify({"answer": "API Key is not configured. Please set it on the Settings page."})
    try:
        rag_chain = rag_pipeline.get_rag_chain(settings['gemini_api_key'])
        if rag_chain is None:
             return jsonify({"answer": "The knowledge base is not yet available. Please process video resources first."})
        answer = rag_chain.invoke(user_question)
        return jsonify({"answer": answer})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/settings', methods=['POST'])
def save_settings():
    data = request.json
    db.settings.update_one({}, {"$set": {"gemini_api_key": data.get('api_key')}}, upsert=True)
    return jsonify({"message": "Settings saved successfully!"})

@app.route('/api/resources', methods=['POST'])
def add_resource():
    data = request.json
    title, url = data.get('title'), data.get('url')
    if not title or not url: return jsonify({"error": "Title and URL are required."}), 400
    resource_doc = {"title": title, "link": url, "status": "processing"}
    result = db.resources.insert_one(resource_doc)
    settings = db.settings.find_one()
    api_key = settings.get('gemini_api_key') if settings else None
    if not api_key:
        db.resources.update_one({"_id": result.inserted_id}, {"$set": {"status": "failed - API Key not set"}})
        return jsonify({"error": "Cannot process resource, API key not set."}), 400
    video_to_process = {"title": title, "link": url}
    thread = threading.Thread(target=process_in_background, args=(video_to_process, api_key, result.inserted_id))
    thread.start()
    return jsonify({"message": f"Resource '{title}' added and is now processing.", "id": str(result.inserted_id)})

@app.route('/api/resources/retry/<resource_id>', methods=['POST'])
def retry_resource(resource_id):
    try:
        doc_id = ObjectId(resource_id)
        resource = db.resources.find_one({"_id": doc_id})
        if not resource: return jsonify({"error": "Resource not found."}), 404
        safe_title = rag_pipeline.sanitize_filename(resource['title'])
        transcript_path = os.path.join(rag_pipeline.TRANSCRIPTS_PATH, f"{safe_title}.txt")
        meta_path = os.path.join(rag_pipeline.TRANSCRIPTS_PATH, f"{safe_title}.meta.json")
        if os.path.exists(transcript_path): os.remove(transcript_path)
        if os.path.exists(meta_path): os.remove(meta_path)
        db.resources.update_one({"_id": doc_id}, {"$set": {"status": "retrying..."}})
        settings = db.settings.find_one()
        api_key = settings.get('gemini_api_key') if settings else None
        if not api_key:
            db.resources.update_one({"_id": doc_id}, {"$set": {"status": "failed - API Key not set"}})
            return jsonify({"error": "Cannot process resource, API key not set."}), 400
        video_to_process = {"title": resource['title'], "link": resource['link']}
        thread = threading.Thread(target=process_in_background, args=(video_to_process, api_key, doc_id))
        thread.start()
        return jsonify({"message": f"Retrying processing for '{resource['title']}'."})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == '__main__':
    os.makedirs("/app_data/transcripts", exist_ok=True)
    app.run(host='0.0.0.0', port=5000)