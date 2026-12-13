export function debounce<T extends unknown[]>(fn: (...a: T) => void, ms: number): (...a: T) => void {
  let timer: ReturnType<typeof setTimeout> | undefined;
  return (...a: T) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...a), ms);
  };
}
