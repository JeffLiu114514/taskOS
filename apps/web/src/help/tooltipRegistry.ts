import type { HelpTooltipEntry } from "../api/client";

export type HelpTooltipRegistry = Record<string, HelpTooltipEntry>;

export function indexTooltipRegistry(entries: HelpTooltipEntry[]): HelpTooltipRegistry {
  return entries.reduce<HelpTooltipRegistry>((registry, entry) => {
    registry[entry.key] = entry;
    return registry;
  }, {});
}
