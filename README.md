# AI-Powered Live Chat with an Instructor

This project is a full-stack web application that allows students to have a "live chat" with a virtual teaching assistant. The AI's knowledge is sourced exclusively from the instructor's video lectures, providing accurate, context-aware answers with the source video.

## Features

- **Live Chat Interface:** A clean, responsive UI for students to ask questions.
- **Retrieval-Augmented Generation (RAG):** The AI uses knowledge retrieved from video transcripts to formulate its answers, **preventing hallucination**.
- **Instructor Portal:** Simple UI for instructors to add new YouTube video links to the AI's knowledge base anytime.
- **Secure Configuration:** A settings page to securely configure the backend API key.
- **Memory Efficient:** The video processing pipeline is designed for incremental updates, preventing memory overload as more content is added.

## Tech Stack

- **Backend:** Flask, Gunicorn
- **AI/ML:** Google Gemini, LangChain, FAISS Vector Store
- **Database:** MongoDB
- **Frontend:** HTML, Bootstrap 5, JavaScript, jQuery
- **Containerization:** Docker, Docker Compose

## How to Run

1.  **Clone the repository:**
    ```bash
    git clone https://github.com/mohitpatil30501/AI-Powered-Live-Chat-with-an-Instructor.git
    ```

2.  **Create the environment file:**
    Create a `.env` file in the root directory and copy the contents from `.env.example` (or provide the necessary variables). The only key you need to provide is your `GEMINI_API_KEY` on the settings page after launch.

3.  **Run with Docker Compose:**
    ```bash
    docker-compose up --build
    ```

4.  **Access the application:**
    -   **AI Chat App:** `http://localhost:5000`
    -   **Mongo Express (Database UI):** `http://localhost:8081`

## Configuration

- Navigate to `http://localhost:5000/settings` to enter your Google Gemini API key.
- Navigate to `http://localhost:5000/resources` to add YouTube video URLs that will form the AI's knowledge base.