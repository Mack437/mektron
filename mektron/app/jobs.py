async def sweep():
    if not settings.get("auto_grab", True) or not tpb.base_urls():
        return
