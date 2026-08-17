from typing import Dict, Any, Optional

class WorkflowEngine:
    @staticmethod
    def get_next_node(flow_json: dict, current_node_id: str) -> Optional[dict]:
        """Find the next node linked by the edges in the flow graph."""
        edges = flow_json.get("edges", [])
        next_node_id = None
        for edge in edges:
            if edge.get("source") == current_node_id:
                next_node_id = edge.get("target")
                break
        
        if not next_node_id:
            return None
            
        nodes = flow_json.get("nodes", [])
        for node in nodes:
            if node.get("id") == next_node_id:
                return node
        return None

    @staticmethod
    def execute_step(flow_json: dict, current_node_id: str, context: Dict[str, Any]) -> Dict[str, Any]:
        """
        Evaluate the current state node and transition to the next step.
        Returns:
            {
                "next_node_id": str,
                "prompt": str,
                "action": str, # e.g. "speak", "collect", "api_call", "book", "hangup"
                "variable": str,
                "action_payload": dict
            }
        """
        nodes = flow_json.get("nodes", [])
        current_node = None
        for node in nodes:
            if node.get("id") == current_node_id:
                current_node = node
                break
                
        if not current_node:
            for node in nodes:
                if node.get("type") == "start" or node.get("id") == "start":
                    current_node = node
                    break
        
        if not current_node:
            return {"next_node_id": None, "prompt": "Hello", "action": "speak"}
            
        node_type = current_node.get("type")
        node_data = current_node.get("data", {})
        
        # Determine transition
        next_node = WorkflowEngine.get_next_node(flow_json, current_node.get("id"))
        next_node_id = next_node.get("id") if next_node else None
        
        if node_type == "start":
            return {
                "next_node_id": next_node_id,
                "prompt": node_data.get("greeting", "Hello!"),
                "action": "speak"
            }
        elif node_type == "collect":
            var_name = node_data.get("variable", "val")
            if context.get(var_name):
                if next_node:
                    return WorkflowEngine.execute_step(flow_json, next_node_id, context)
            return {
                "next_node_id": next_node_id,
                "prompt": node_data.get("prompt", "Please provide details."),
                "action": "collect",
                "variable": var_name
            }
        elif node_type == "booking":
            return {
                "next_node_id": next_node_id,
                "prompt": node_data.get("prompt", "Let's schedule a meeting."),
                "action": "book"
            }
        elif node_type == "integration":
            return {
                "next_node_id": next_node_id,
                "prompt": "Processing request...",
                "action": "api_call",
                "action_payload": {
                    "url": node_data.get("url"),
                    "method": node_data.get("method", "POST"),
                    "body": node_data.get("body", {})
                }
            }
        elif node_type == "end":
            return {
                "next_node_id": None,
                "prompt": node_data.get("message", "Goodbye!"),
                "action": "hangup"
            }
            
        return {
            "next_node_id": next_node_id,
            "prompt": "I see. Let's continue.",
            "action": "speak"
        }
