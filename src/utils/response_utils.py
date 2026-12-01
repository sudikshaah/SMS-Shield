from flask import jsonify

def error_response(code, message, http_status):
    return jsonify({
        "status": "error",
        "error": {"code": code, "message": message}
    }), http_status
