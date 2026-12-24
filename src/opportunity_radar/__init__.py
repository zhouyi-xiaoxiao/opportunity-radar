"""A dependency-free public opportunity radar."""
__version__ = "0.2.0"
from .models import SourceSpec, ScoringProfile, OpportunityItem, ScoredOpportunity, DigestReport
from .scoring import score_item, rank
