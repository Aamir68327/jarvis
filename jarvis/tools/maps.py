import webbrowser
from urllib.parse import urlencode

import structlog

from jarvis.tools.registry import register_tool

logger = structlog.get_logger(__name__)

_TRAVEL_MODES = {'driving', 'walking', 'bicycling', 'transit'}


@register_tool(
    name='show_route_on_google_maps',
    description=(
        'Show Google Maps directions between two places in the user\'s default browser. '
        'Use this whenever the user asks for a route, directions, navigation, or how '
        'to get from one place to another.'
    ),
    parameters={
        'type': 'object',
        'properties': {
            'origin': {'type': 'string', 'description': 'The starting place or address.'},
            'destination': {'type': 'string', 'description': 'The destination place or address.'},
            'travel_mode': {
                'type': 'string',
                'enum': ['driving', 'walking', 'bicycling', 'transit'],
                'description': 'Optional travel mode. Defaults to driving.',
            },
        },
        'required': ['origin', 'destination'],
    },
)
async def show_route_on_google_maps(
    origin: str, destination: str, travel_mode: str = 'driving'
) -> str:
    '''Open Google Maps directions for *origin* to *destination*.'''
    origin, destination = origin.strip(), destination.strip()
    if not origin or not destination:
        return 'Please provide both a starting point and a destination.'

    mode = travel_mode.lower().strip()
    if mode not in _TRAVEL_MODES:
        mode = 'driving'

    url = 'https://www.google.com/maps/dir/?' + urlencode(
        {'api': '1', 'origin': origin, 'destination': destination, 'travelmode': mode}
    )
    logger.info('google_maps_route_requested', origin=origin, destination=destination, mode=mode)
    try:
        webbrowser.open(url)
        return f'Showing {mode} directions from {origin} to {destination} in Google Maps.'
    except Exception as exc:
        logger.error('google_maps_route_failed', error=str(exc))
        return f'Failed to open Google Maps directions: {exc}'
