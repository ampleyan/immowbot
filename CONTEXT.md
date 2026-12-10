# Immowbot Buyer Workspace

A property-discovery workspace for quickly identifying Belgian listings worth contacting and reducing review noise.

## Search and listings

**Listing**:
A property found on a supported real-estate portal and stored for review.
_Avoid_: Property result, scrape result

**Passing listing**:
A listing that satisfies the configured hard search filters and receives a score.
_Avoid_: Good listing, accepted property

**Excluded listing**:
A stored listing that fails one or more configured hard filters and is hidden unless explicitly shown.
_Avoid_: Rejected listing, discarded property

**Delta search**:
A collection run that discovers search-result URLs but fetches details only for listings not seen previously.
_Avoid_: Date search, incremental date range

## Review

**Status**:
Where a listing sits in the user's decision process: Pending, Interested, Contacted, Visit planned, Offer, On hold or Rejected.
_Avoid_: Stage, state

**Triage**:
What needs the user's attention right now, independent of Status: New, Changed or Follow-ups.
_Avoid_: Inbox, queue

## Map

**Map view**:
A geographic companion to the filtered listing list, showing mappable listings as score-aware markers.
_Avoid_: Location tab, geographic search

**Mappable listing**:
A listing with usable latitude and longitude. Listings without coordinates remain available in the list but do not receive a marker.
_Avoid_: Geocoded listing

**Marker style**:
How a listing's marker looks on the Map view: a **Price pill** (price only, the default) or a **Card** (photo, price, bedrooms, surface and score). The user toggles it from the Map view header.
_Avoid_: Map card, marker mode

**Marker popup**:
A compact summary opened by selecting a map marker; it can open the existing listing detail panel.
_Avoid_: Tooltip
