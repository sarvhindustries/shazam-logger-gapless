import spotipy
from spotipy.oauth2 import SpotifyOAuth
import os

class SpotifyHandler:
    def __init__(self, config):
        self.enabled = config.get('enabled', False)
        self.playlist_id = config.get('playlist_id')
        self.client_id = config.get('client_id')
        self.client_secret = config.get('client_secret')
        self.redirect_uri = "http://localhost:8888/callback"
        
        if not all([self.client_id, self.client_secret, self.playlist_id]):
            self.enabled = False
            return

        try:
            self.sp = spotipy.Spotify(auth_manager=SpotifyOAuth(
                client_id=self.client_id,
                client_secret=self.client_secret,
                redirect_uri=self.redirect_uri,
                scope="playlist-modify-public playlist-modify-private"
            ))
            self.enabled = True
        except Exception as e:
            print(f"Spotify Auth Error: {e}")
            self.enabled = False

    def add_and_get_url(self, title, artist):
        try:
            query = f"track:{title} artist:{artist}"
            results = self.sp.search(q=query, limit=1, type='track')
            tracks = results.get('tracks', {}).get('items', [])
            
            if not tracks:
                return None
                
            track_uri = tracks[0]['uri']
            track_url = tracks[0]['external_urls'].get('spotify')
            
            # AUTOMATIC ADD TO PLAYLIST
            if self.enabled and self.playlist_id:
                self.sp.playlist_add_items(self.playlist_id, [track_uri])
                
            return track_url
        except Exception as e:
            print(f"Spotify Error: {e}")
            return None
