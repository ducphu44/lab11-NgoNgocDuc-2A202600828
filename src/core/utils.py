"""
Lab 11 — Helper Utilities
"""
from google.genai import types


async def chat_with_agent(agent, runner, user_message: str, session_id=None):
    """Send a message to the agent and get the response.

    Args:
        agent: The LlmAgent instance
        runner: The InMemoryRunner instance
        user_message: Plain text message to send
        session_id: Optional session ID to continue a conversation

    Returns:
        Tuple of (response_text, session)
    """
    user_id = "student"
    app_name = runner.app_name

    session = None
    if session_id is not None:
        try:
            import inspect
            if inspect.iscoroutinefunction(runner.session_service.get_session):
                session = await runner.session_service.get_session(app_name=app_name, user_id=user_id, session_id=session_id)
            else:
                session = runner.session_service.get_session(app_name=app_name, user_id=user_id, session_id=session_id)
        except (ValueError, KeyError):
            pass

    if session is None:
        try:
            import inspect
            if inspect.iscoroutinefunction(runner.session_service.create_session):
                session = await runner.session_service.create_session(app_name=app_name, user_id=user_id)
            else:
                session = runner.session_service.create_session(app_name=app_name, user_id=user_id)
        except Exception:
            pass

    content = types.Content(
        role="user",
        parts=[types.Part.from_text(text=user_message)],
    )

    if hasattr(runner, 'plugins') and runner.plugins:
        for plugin in runner.plugins:
            if hasattr(plugin, 'on_user_message_callback'):
                plugin_result = await plugin.on_user_message_callback(
                    invocation_context=None,
                    user_message=content
                )
                if plugin_result:
                    return plugin_result.parts[0].text, None

    final_response = ""
    import asyncio
    for attempt in range(5):
        try:
            async for event in runner.run_async(
                user_id=user_id, session_id=session.id, new_message=content
            ):
                if hasattr(event, "content") and event.content and event.content.parts:
                    for part in event.content.parts:
                        if hasattr(part, "text") and part.text:
                            final_response += part.text
            break # Success, exit retry loop
        except Exception as e:
            if ("429" in str(e) or "503" in str(e)) and attempt < 4:
                print(f"API Error ({str(e)[:3]}) inside chat_with_agent. Waiting 30s before retry {attempt+1}/5...")
                await asyncio.sleep(30)
            else:
                raise e

    if hasattr(runner, 'plugins') and runner.plugins:
        callback_context = None
        model_response = types.Content(parts=[types.Part.from_text(text=final_response)])
        for plugin in reversed(runner.plugins):
            if hasattr(plugin, 'after_model_callback'):
                try:
                    import inspect
                    if inspect.iscoroutinefunction(plugin.after_model_callback):
                        model_response = await plugin.after_model_callback(
                            callback_context=callback_context,
                            llm_response=model_response
                        )
                    else:
                        model_response = plugin.after_model_callback(
                            callback_context=callback_context,
                            llm_response=model_response
                        )
                except Exception as e:
                    print(f"Warning: output plugin failed: {e}")
        
        final_response = ""
        if model_response and model_response.parts:
            for part in model_response.parts:
                if hasattr(part, "text") and part.text:
                    final_response += part.text

    return final_response, session
