import type { Store, StoreInput, User } from '../types';

/** mock 계정. 로그인하면 이 사람으로 들어감 */
let user: User = { id: 1, name: '김사장', email: 'owner@orderfit.kr' };

/** mock 매장. 회원가입하면 null로 바뀌어서 매장 등록 화면부터 시작함 */
// 이번 접속에서 매장 등록했는지 (빈 데이터 모드에서도 등록한 매장은 보여주려고)
let registeredNow = false;
let store: Store | null = { id: 1, name: '오더핏 커피 본점', businessType: 'cafe', address: '서울특별시 마포구 월드컵북로 21' };

export const accountMock = {
  login: () => ({ accessToken: 'mock-access-token' }),
  signup: (input: { name: string; email: string }) => {
    user = { id: 2, name: input.name, email: input.email };
    store = null;
    return { accessToken: 'mock-access-token' };
  },
  me: () => user,
  getStore: () => store,
  registeredNow: () => registeredNow,
  createStore: (input: StoreInput & { businessType: string }) => {
    store = { id: 1, ...input };
    registeredNow = true;
    return store;
  },
  updateStore: (input: StoreInput & { businessType: string }) => {
    store = { id: store?.id ?? 1, ...input };
    return store;
  },
};
