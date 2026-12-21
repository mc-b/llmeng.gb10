"""Medien- und Bestandsfilter für die Qdrant-Suche."""


def media_filters(models, record_type=None, railway=None, vehicle_class=None, vehicle_number=None, image_type=None, scene_type=None, inventory_kind=None, in_collection=None):
    values=(('record_type',record_type),('railway',railway),('vehicle_classes',vehicle_class),
            ('vehicle_numbers',vehicle_number),('image_type',image_type),('scene_type',scene_type),
            ('inventory_kind',inventory_kind),('in_collection',in_collection))
    return [models.FieldCondition(key=k,match=models.MatchValue(value=str(v))) for k,v in values if v is not None]

def inventory_exclusion(models, scope=None, config=None):
    scopes = [scope] if isinstance(scope, str) else (scope or [])
    scopes = [s.strip('/') for s in scopes]
    areas = [area for settings in getattr(config, 'KB_SETTINGS', {}).values()
             for area in getattr(settings, 'SEARCH_EXCLUDE_AREAS', ())]
    return [models.FieldCondition(key='areas', match=models.MatchValue(value=area))
            for area in areas if not any(scope == area or scope.startswith(area + '/') for scope in scopes)]
