import type { SalesUploadColumns, SalesUploadFailure, SalesUploadPreview, SalesUploadResult, UnmatchedMenu } from '../types';
import { at, day } from './time';
import { menusMock } from './menus';
import { menuAliasesMock } from './menuAliases';

/** 서버 COLUMN_ALIASES와 같은 자동 열 찾기 (#173) */
const COLUMN_ALIASES = {
  dateColumn: ['sale_date', '판매일자', '판매일'],
  menuColumn: ['menu_name', '메뉴명', '메뉴'],
  quantityColumn: ['quantity', '판매수량', '수량'],
} as const;

const suggest = (columns: string[]): SalesUploadColumns => ({
  dateColumn: COLUMN_ALIASES.dateColumn.find((name) => columns.includes(name)) ?? null,
  menuColumn: COLUMN_ALIASES.menuColumn.find((name) => columns.includes(name)) ?? null,
  quantityColumn: COLUMN_ALIASES.quantityColumn.find((name) => columns.includes(name)) ?? null,
});

const isXlsx = (file: File) => file.name.toLowerCase().endsWith('.xlsx');

/** mock은 브라우저에서 xlsx를 못 읽어서 POS 엑셀 예시(열 이름이 다름)를 돌려줌 */
const xlsxSample = (): { columns: string[]; rows: string[][] } => ({
  columns: ['매출일자', '상품명', '판매개수', '실판매금액'],
  rows: [
    [day(-1), '아메리카노', '42', '189000'],
    [day(-1), '카페라떼', '18', '90000'],
    [day(-1), '치즈케이크', '5', '32500'],
    [day(0), '아메리카노', '38', '171000'],
    [day(0), '카페라떼', '21', '105000'],
  ],
});

const readCsv = async (file: File): Promise<{ columns: string[]; rows: string[][] }> => {
  const lines = (await file.text()).replace(/^﻿/, '').split(/\r?\n/).filter((line) => line.trim());
  const [header = '', ...body] = lines;
  return { columns: header.split(',').map((cell) => cell.trim()), rows: body.map((line) => line.split(',').map((cell) => cell.trim())) };
};

const readTable = (file: File) => (isXlsx(file) ? Promise.resolve(xlsxSample()) : readCsv(file));

/** 서버와 같은 형식·지정 열 검사 (#173). 실패하면 서버처럼 400 메시지 */
function resolveColumns(columns: string[], picked?: SalesUploadColumns): [number, number, number] {
  const auto = suggest(columns);
  const chosen = { dateColumn: picked?.dateColumn || auto.dateColumn, menuColumn: picked?.menuColumn || auto.menuColumn, quantityColumn: picked?.quantityColumn || auto.quantityColumn };
  const missing = Object.entries(chosen).filter(([, name]) => name && !columns.includes(name)).map(([, name]) => name);
  if (missing.length) throw new Error(`지정한 열이 파일에 없습니다: ${missing.join(', ')}`);
  if (!chosen.dateColumn || !chosen.menuColumn || !chosen.quantityColumn) throw new Error('필수 컬럼이 없습니다: 판매일자, 메뉴명, 판매수량 열을 골라주세요.');
  const names = [chosen.dateColumn, chosen.menuColumn, chosen.quantityColumn];
  if (new Set(names).size < names.length) throw new Error('같은 열을 두 항목에 지정했습니다.');
  return [columns.indexOf(chosen.dateColumn), columns.indexOf(chosen.menuColumn), columns.indexOf(chosen.quantityColumn)];
}

/** 메뉴 판매 CSV 양식 (다운로드용 예시). 재료 사용량은 서버가 레시피로 계산함 */
export const SALES_CSV_TEMPLATE = `판매일자,메뉴명,판매수량\n${day(0)},아메리카노,42\n${day(0)},카페라떼,18\n${day(0)},치즈케이크,5\n`;

const history: SalesUploadResult[] = [
  { id: 4, fileName: `menu_sales_${day(-1)}.csv`, uploadedAt: at(-1, 23, 42), total: 12, success: 12, failed: 0, failures: [], unmatched: [], warnings: [] },
  { id: 3, fileName: `menu_sales_${day(-2)}.csv`, uploadedAt: at(-2, 23, 38), total: 12, success: 0, failed: 1, failures: [], rejected: true, unmatched: [], warnings: [] },
  { id: 2, fileName: `menu_sales_${day(-3)}.csv`, uploadedAt: at(-3, 23, 45), total: 11, success: 11, failed: 0, failures: [], unmatched: [], warnings: [] },
  { id: 1, fileName: `menu_sales_${day(-4)}.csv`, uploadedAt: at(-4, 23, 41), total: 12, success: 12, failed: 0, failures: [], unmatched: [], warnings: [] },
];

/** 올린 파일을 진짜로 읽어서 날짜 형식, 메뉴명, 수량 검사함 (서버가 할 일 흉내). 고른 열 기준 (#173)
 *  메뉴명은 정확히 일치 → 별칭 일치 순서, 못 찾은 이름은 unmatched (#174) */
function checkRows(rows: string[][], [dateAt, menuAt, quantityAt]: [number, number, number]): { total: number; failures: SalesUploadFailure[]; unmatched: UnmatchedMenu[] } {
  const names = new Set(menusMock.names());
  const failures: SalesUploadFailure[] = [];
  const unmatched = new Map<string, UnmatchedMenu>();
  rows.forEach((cells, index) => {
    const [date = '', name = '', quantity = ''] = [cells[dateAt], cells[menuAt], cells[quantityAt]];
    const row = index + 2; // 1행은 제목
    const content = [date, name, quantity].filter(Boolean).join(' · ');
    if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) {
      failures.push({ row, content, reason: '날짜 형식이 올바르지 않아요', hint: 'YYYY-MM-DD 형식으로 수정해주세요.' });
    } else if (!/^\d+$/.test(quantity)) {
      failures.push({ row, content, reason: '판매수량이 올바르지 않아요', hint: '판매한 잔(개) 수를 숫자로 입력해주세요.' });
    } else if (!names.has(name) && !menuAliasesMock.resolve(name)) {
      failures.push({ row, content, reason: '등록되지 않은 메뉴명이에요', hint: "메뉴를 등록하거나 위 '메뉴 이름 연결'에서 내 메뉴와 연결해주세요." });
      const entry = unmatched.get(name) ?? { name, rows: [], quantity: 0 };
      unmatched.set(name, { ...entry, rows: [...entry.rows, row], quantity: entry.quantity + Number(quantity) });
    }
  });
  return { total: rows.length, failures, unmatched: [...unmatched.values()] };
}

const MOCK_MILK_STOCK = 3000; // 재고 부족 경고 확인용 우유 기록 재고 (ml)

export const salesMock = {
  history: () => history,
  preview: async (file: File): Promise<SalesUploadPreview> => {
    if (!/\.(csv|xlsx)$/i.test(file.name)) throw new Error('CSV 또는 엑셀(.xlsx) 파일만 업로드 가능합니다.');
    const { columns, rows } = await readTable(file);
    if (!columns.some(Boolean)) throw new Error('빈 파일입니다. 첫 줄에 열 이름이 있어야 합니다.');
    return { fileName: file.name, sheetName: isXlsx(file) ? 'Sheet1' : null, columns, rows: rows.slice(0, 5), totalRows: rows.length, suggested: suggest(columns) };
  },
  upload: async (file: File, columns?: SalesUploadColumns) => {
    const table = await readTable(file);
    const picked = resolveColumns(table.columns, columns);
    const { total, failures, unmatched } = checkRows(table.rows, picked);
    // 재고 기록 부족 경고 (#185, 서버 warnings 와 같은 모양): 라떼류 1잔 = 우유 200ml, mock 우유 기록 3,000ml 기준
    const latteCups = table.rows.filter((row) => (row[picked[1]] ?? '').includes('라떼')).reduce((sum, row) => sum + (Number(row[picked[2]]) || 0), 0);
    const milkNeeded = latteCups * 200;
    const warnings = !failures.length && milkNeeded > MOCK_MILK_STOCK
      ? [{ productId: 3, productName: '우유', unit: 'ml', recordedStock: MOCK_MILK_STOCK, required: milkNeeded, shortage: milkNeeded - MOCK_MILK_STOCK }]
      : [];
    const result: SalesUploadResult = {
      id: Math.max(0, ...history.map((entry) => entry.id)) + 1,
      fileName: file.name,
      uploadedAt: new Date().toISOString(),
      total,
      // 서버랑 똑같이: 한 줄이라도 틀리면 전체 저장 안 됨
      success: failures.length ? 0 : total,
      failed: failures.length,
      failures,
      rejected: failures.length > 0,
      unmatched,
      warnings,
    };
    history.unshift(result);
    return result;
  },
};
