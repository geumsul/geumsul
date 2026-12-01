import type { SalesUploadFailure, SalesUploadResult } from '../types';
import { at, day } from './time';
import { itemsMock } from './items';

/** CSV 양식 (다운로드용 예시) */
export const SALES_CSV_TEMPLATE = `판매일자,품목명,판매수량,단위,판매금액\n${day(0)},양파,3.5,kg,0\n`;

const history: SalesUploadResult[] = [
  { id: 4, fileName: `sales_${day(-1)}.csv`, uploadedAt: at(-1, 23, 42), total: 248, success: 246, failed: 2, failures: [] },
  { id: 3, fileName: `sales_${day(-2)}.csv`, uploadedAt: at(-2, 23, 38), total: 231, success: 231, failed: 0, failures: [] },
  { id: 2, fileName: `sales_${day(-3)}.csv`, uploadedAt: at(-3, 23, 45), total: 257, success: 257, failed: 0, failures: [] },
  { id: 1, fileName: `sales_${day(-4)}.csv`, uploadedAt: at(-4, 23, 41), total: 219, success: 218, failed: 1, failures: [] },
];

/** 올린 CSV를 진짜로 읽어서 날짜 형식이랑 품목명 검사함 (서버가 할 일 흉내) */
function checkCsv(text: string): { total: number; failures: SalesUploadFailure[] } {
  const names = new Set(itemsMock.list().map((item) => item.name));
  const rows = text.replace(/^﻿/, '').split(/\r?\n/).slice(1).filter((line) => line.trim());
  const failures: SalesUploadFailure[] = [];
  rows.forEach((line, index) => {
    const [date = '', name = '', quantity = ''] = line.split(',').map((cell) => cell.trim());
    const row = index + 2; // 1행은 제목
    const content = [date, name, quantity].filter(Boolean).join(' · ');
    if (!/^\d{4}-\d{2}-\d{2}$/.test(date)) {
      failures.push({ row, content, reason: '날짜 형식이 올바르지 않아요', hint: 'YYYY-MM-DD 형식으로 수정해주세요.' });
    } else if (!names.has(name)) {
      failures.push({ row, content, reason: '등록되지 않은 품목명이에요', hint: '품목 관리에 등록된 이름과 똑같이 써주세요.' });
    } else if (Number.isNaN(Number(quantity)) || quantity === '') {
      failures.push({ row, content, reason: '판매수량이 숫자가 아니에요', hint: '숫자만 입력해주세요.' });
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
      success: total - failures.length,
      failed: failures.length,
      failures,
    };
    history.unshift(result);
    return result;
  },
};
