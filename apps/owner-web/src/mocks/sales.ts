import type { SalesUploadFailure, SalesUploadResult } from '../types';
import { at, day } from './time';
import { menusMock } from './menus';

/** 메뉴 판매 CSV 양식 (다운로드용 예시). 재료 사용량은 서버가 레시피로 계산함 */
export const SALES_CSV_TEMPLATE = `판매일자,메뉴명,판매수량\n${day(0)},아메리카노,42\n${day(0)},카페라떼,18\n${day(0)},치즈케이크,5\n`;

const history: SalesUploadResult[] = [
  { id: 4, fileName: `menu_sales_${day(-1)}.csv`, uploadedAt: at(-1, 23, 42), total: 12, success: 12, failed: 0, failures: [] },
  { id: 3, fileName: `menu_sales_${day(-2)}.csv`, uploadedAt: at(-2, 23, 38), total: 12, success: 0, failed: 1, failures: [], rejected: true },
  { id: 2, fileName: `menu_sales_${day(-3)}.csv`, uploadedAt: at(-3, 23, 45), total: 11, success: 11, failed: 0, failures: [] },
  { id: 1, fileName: `menu_sales_${day(-4)}.csv`, uploadedAt: at(-4, 23, 41), total: 12, success: 12, failed: 0, failures: [] },
];

/** 올린 CSV를 진짜로 읽어서 날짜 형식, 메뉴명, 수량 검사함 (서버가 할 일 흉내) */
function checkCsv(text: string): { total: number; failures: SalesUploadFailure[] } {
  const names = new Set(menusMock.names());
  const rows = text.replace(/^﻿/, '').split(/\r?\n/).slice(1).filter((line) => line.trim());
  const failures: SalesUploadFailure[] = [];
  rows.forEach((line, index) => {
    const [date = '', name = '', quantity = ''] = line.split(',').map((cell) => cell.trim());
    const row = index + 2; // 1행은 제목
    const content = [date, name, quantity].filter(Boolean).join(' · ');
    if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) {
      failures.push({ row, content, reason: '날짜 형식이 올바르지 않아요', hint: 'YYYY-MM-DD 형식으로 수정해주세요.' });
    } else if (!names.has(name)) {
      failures.push({ row, content, reason: '등록되지 않은 메뉴명이에요', hint: '메뉴·레시피에 등록된 이름과 똑같이 써주세요.' });
    } else if (!/^\d+$/.test(quantity)) {
      failures.push({ row, content, reason: '판매수량이 올바르지 않아요', hint: '판매한 잔(개) 수를 숫자로 입력해주세요.' });
    }
  });
  return { total: rows.length, failures };
}

export const salesMock = {
  history: () => history,
  upload: async (file: File) => {
    const { total, failures } = checkCsv(await file.text());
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
    };
    history.unshift(result);
    return result;
  },
};
