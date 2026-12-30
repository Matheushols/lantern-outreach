/** Finds a part of the page. The page is ours, so a missing part is a mistake of ours too. */
export function part<T extends HTMLElement = HTMLElement>(id: string): T {
  const element = document.getElementById(id);
  if (!element) throw new Error(`Missing part of the page: ${id}`);
  return element as T;
}
