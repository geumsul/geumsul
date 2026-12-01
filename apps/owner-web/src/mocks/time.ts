/** mock 날짜를 오늘 기준으로 만들어줌 (그래야 '오늘', '어제' 표시가 맞음) */

const pad = (n: number) => String(n).padStart(2, '0');

/** 오늘에서 days일 전/후 시각 (ISO, 로컬 시간) */
export function at(days: number, hour = 0, minute = 0) {
  const date = new Date();
  date.setDate(date.getDate() + days);
  date.setHours(hour, minute, 0, 0);
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(hour)}:${pad(minute)}:00`;
}

/** 오늘에서 days일 전/후 날짜 (YYYY-MM-DD) */
export function day(days: number) {
  return at(days).slice(0, 10);
}
