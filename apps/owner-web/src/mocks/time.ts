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

/** 지금이 더운 철인지 (5~9월). mock에서 아이스/따뜻한 음료 컵 비율 정할 때 씀 */
export function isWarmSeason() {
  const month = new Date().getMonth() + 1;
  return month >= 5 && month <= 9;
}

/** 내일이 주말인지 (초안은 내일 입고 기준) */
export function isTomorrowWeekend() {
  const tomorrow = new Date();
  tomorrow.setDate(tomorrow.getDate() + 1);
  return tomorrow.getDay() === 0 || tomorrow.getDay() === 6;
}

const WEEKDAYS = ['일', '월', '화', '수', '목', '금', '토'];

/** 내일 요일 이름 (예: 수요일) */
export function tomorrowWeekday() {
  const tomorrow = new Date();
  tomorrow.setDate(tomorrow.getDate() + 1);
  return `${WEEKDAYS[tomorrow.getDay()]}요일`;
}
