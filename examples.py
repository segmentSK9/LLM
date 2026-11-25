from schema import DAYS

def request(formal=(),cold=(),forbidden=(),repeat=True):
    return {'days':[{'day':d,'formality':'formal' if i in formal else 'casual','min_warmth':3 if i in cold else 1} for i,d in enumerate(DAYS)],'avoid_same_bottom_consecutive_days':repeat,'forbidden_item_ids':list(forbidden)}
EXAMPLES={'Interview + cold':('Plan three outfits: Tuesday interview, Wednesday cold, no repeated trousers on consecutive days.',request((1,),(2,))), 'No shoes available':('Plan three outfits but exclude all four pairs of shoes.',request(forbidden=[f'shoes_{i:02}' for i in range(1,5)])), 'Everyday outfits':('Three casual outfits, no consecutive repeated trousers.',request())}
