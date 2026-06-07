from flask import Flask, request, jsonify, render_template
from flask_cors import CORS

from workflows.orchestration_engine import OrchestrationEngine
from config.settings import settings

app = Flask(__name__)
CORS(app)

engine = OrchestrationEngine()


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/chat', methods=['POST'])
def chat():
    """
    Main chat endpoint. Handles intent extraction, field collection,
    auto-execution, and summarization — all in one round-trip when possible.

    Payload:
        message (str): User's natural language message
        session_id (str, optional): Session ID for multi-turn context
        verbosity (str, optional): "concise" | "detailed" | "all"
    """
    data = request.json
    message = data.get('message', '').strip()
    session_id = data.get('session_id')
    verbosity = data.get('verbosity', settings.DEFAULT_VERBOSITY)

    if not message:
        return jsonify({"status": "error", "response": "Message cannot be empty."}), 400

    result = engine.handle_chat(message, session_id=session_id, verbosity=verbosity)
    return jsonify(result)


@app.route('/execute_tool', methods=['POST'])
def execute_tool():
    """
    Direct tool execution endpoint for programmatic access.
    Bypasses intent extraction — caller specifies tool + fields directly.

    Payload:
        tool_name (str): Name of the tool to execute
        fields (dict): Required fields for the tool
        verbosity (str, optional): "concise" | "detailed" | "all"
    """
    data = request.json
    tool_name = data.get('tool_name')
    fields = data.get('fields', {})
    verbosity = data.get('verbosity', settings.DEFAULT_VERBOSITY)

    if not tool_name:
        return jsonify({"status": "error", "response": "Tool name is required."}), 400

    result = engine.execute_tool(tool_name, fields, verbosity=verbosity)
    return jsonify(result)


@app.route('/tools', methods=['GET'])
def list_tools():
    """Returns all registered SAP tools with their descriptions and required fields."""
    tools = []
    for name, tool in engine.registry.tools.items():
        tools.append({
            "name": tool.name,
            "description": tool.description,
            "required_fields": tool.required_fields,
            "endpoint_template": tool.endpoint_template,
        })
    return jsonify({"tools": tools})


@app.route('/reset', methods=['POST'])
def reset():
    """Clear a specific session or create a fresh one."""
    data = request.json or {}
    session_id = data.get('session_id')

    if session_id:
        engine.memory.reset_session(session_id)
        return jsonify({"status": "ok", "message": "Session cleared."})
    else:
        return jsonify({"status": "ok", "message": "No session_id provided. Nothing to reset."})


@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint."""
    return jsonify({
        "status": "healthy",
        "active_sessions": engine.memory.active_session_count,
        "registered_tools": len(engine.registry.tools),
    })


if __name__ == '__main__':
    app.run(
        debug=settings.FLASK_DEBUG,
        host=settings.FLASK_HOST,
        port=settings.FLASK_PORT,
    )
