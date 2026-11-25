from collections.abc import Mapping, Sequence


def resolve_authority(
    roles: Sequence[str],
    designation: str | None,
    mapping: Mapping[str, int],
    default_authority: int = 3,
) -> int:
    """Resolve the most privileged mapped level; lower numbers mean more authority."""
    normalized_mapping = {name.strip().casefold(): level for name, level in mapping.items()}
    candidates = [*roles]
    if designation:
        candidates.append(designation)
    levels = [
        normalized_mapping[name.strip().casefold()]
        for name in candidates
        if name.strip().casefold() in normalized_mapping
    ]
    if not levels:
        return default_authority
    return min(levels)
