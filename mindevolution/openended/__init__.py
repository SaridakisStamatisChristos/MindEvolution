"""Open-ended, bounded research campaigns over Python source genomes."""
from .curriculum import Curriculum, Task, make_task
from .campaign import Campaign, CampaignStore

__all__ = ["Curriculum", "Task", "make_task", "Campaign", "CampaignStore"]
