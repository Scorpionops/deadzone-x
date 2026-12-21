from config.settings import PRIMARY_LINK, SECONDARY_LINK


class LinkSimulator:
    def __init__(self, primary_up: bool = True, secondary_up: bool = True):
        self.links = {
            PRIMARY_LINK: primary_up,
            SECONDARY_LINK: secondary_up,
        }

    def is_up(self, link_name: str) -> bool:
        return self.links.get(link_name, False)

    def set_link(self, link_name: str, up: bool) -> None:
        self.links[link_name] = up

    def send_packet(self, link_name: str, payload: str) -> bool:
        if not self.is_up(link_name):
            return False
        return True