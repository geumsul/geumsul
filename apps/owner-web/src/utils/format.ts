/** 날짜·금액 보여주는 함수들. API는 ISO 문자열로 준다고 보고 여기서 한국어로 바꿈 */

const WEEKDAYS = ['일', '월', '화', '수', '목', '금', '토'];

const toDate = (value: string) => new Date(value.length === 10 ? `${value}T00:00:00` : value);

const sameDay = (a: Date, b: Date) => a.toDateString() === b.toDateString();

/** 2026년 11월 30일 */
export function formatDate(value: string) {
  const date = toDate(value);
  return `${date.getFullYear()}년 ${date.getMonth() + 1}월 ${date.getDate()}일`;
}

/** 월요일 */
export function formatWeekday(value: string) {
  return `${WEEKDAYS[toDate(value).getDay()]}요일`;
}

/** 11월 30일 */
export function formatMonthDay(value: string) {
  const date = toDate(value);
  return `${date.getMonth() + 1}월 ${date.getDate()}일`;
}

/** 30 (날짜 카드에 크게 쓰는 거) */
export function formatDayOfMonth(value: string) {
  return String(toDate(value).getDate());
}

/** 11/30 (월) */
export function formatShortDay(value: string) {
  const date = toDate(value);
  return `${date.getMonth() + 1}/${date.getDate()} (${WEEKDAYS[date.getDay()]})`;
}

/** 오전 9:24 */
export function formatTime(value: string) {
  const date = toDate(value);
  const hour = date.getHours();
  return `${hour < 12 ? '오전' : '오후'} ${hour % 12 || 12}:${String(date.getMinutes()).padStart(2, '0')}`;
}

/** 오늘 오전 9:24 / 어제 오후 10:30 / 11월 28일 오전 9:50 */
export function formatRelative(value: string) {
  const date = toDate(value);
  const today = new Date();
  const yesterday = new Date(today);
  yesterday.setDate(today.getDate() - 1);
  const dayLabel = sameDay(date, today) ? '오늘' : sameDay(date, yesterday) ? '어제' : formatMonthDay(value);
  return `${dayLabel} ${formatTime(value)}`;
}

/** 2026.11.30 23:42 */
export function formatDateTime(value: string) {
  const date = toDate(value);
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${date.getFullYear()}.${pad(date.getMonth() + 1)}.${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

/** 287,400 */
export function formatNumber(value: number) {
  return value.toLocaleString('ko-KR');
}

/** 192만 */
export function formatManwon(value: number) {
  return `${Math.round(value / 10000).toLocaleString('ko-KR')}만`;
}

/** 오늘 날짜 (YYYY-MM-DD, 한국 시간 기준) */
export function todayString() {
  const date = new Date();
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
}

/** 금액. 서버에 아직 없는 값(null)은 "-" */
export function formatWon(value: number | null) {
  return value === null ? '-' : value.toLocaleString('ko-KR');
}


/** 오늘보다 며칠 지났는지 (YYYY-MM-DD 기준, 안 지났으면 0 이하) */
export function daysPast(value: string) {
  const day = 24 * 60 * 60 * 1000;
  return Math.round((toDate(todayString()).getTime() - toDate(value.slice(0, 10)).getTime()) / day);
}

/**
 * 시각 → 그 사람 날짜 (YYYY-MM-DD, 로컬 = 한국 시간)
 * 서버 created_at 은 UTC("...Z")라 앞 10글자만 자르면 오전 9시 전 발주가 전날로 묶임 (#95)
 */
export function localDateString(value: string) {
  const date = toDate(value);
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
}
