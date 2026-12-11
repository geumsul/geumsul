import { Fragment, useState } from 'react';
import { draftsApi, modelVersionsApi, suppliersApi } from '../api';
import type { ColdStartBasis, ColdStartMethod, DraftDetail, DraftGenerateResult, DraftGenerateWarning, DraftItem, DraftModel, DraftStatus, Supplier } from '../types';
import { useAsync } from '../hooks/useAsync';
import { formatDate, formatDayOfMonth, formatRelative, formatWeekday, formatWon, localDateString } from '../utils/format';

/** 입고 예정일. 서버에 아직 없으면 생성일로 보여줌 */
// created_at 은 UTC라 한국 날짜로 바꿈 (앞 10글자만 자르면 오전 9시 전 초안이 전날로 보임)
const dateOf = (draft: { targetDate: string | null; createdAt: string }) => draft.targetDate ?? localDateString(draft.createdAt);
/** 수량 표시. 서버에 없는 값은 "-" */
const qty = (value: number | null, unit: string) => (value === null ? '-' : `${value.toLocaleString()} ${unit}`);
import { Icon } from '../components/Icon';
import { PageHeading } from '../components/PageHeading';
import { SupplierModal } from '../components/SupplierModal';
import { DRAFT_STATUS_LABEL, DraftStatusBadge, StatusBadge } from '../components/StatusBadge';
import { AsyncView, EmptyState } from '../components/StateView';
import { EVENT_TYPE_LABEL } from './StoreEventsPage';

const NEW_SUPPLIER = 'new';

/**
 * 거래처 미지정 품목 행에서 바로 거래처 고르기. "+ 새 거래처 추가" 고르면 모달 띄움
 * 고르면 그 품목(품목 관리)의 거래처가 바뀜
 */
function SupplierPicker({ item, suppliers, disabled, onPick, onAddNew }: { item: DraftItem; suppliers: Supplier[]; disabled: boolean; onPick: (supplierId: number) => void; onAddNew: () => void }) {
  return (
    <select className="draft-supplier-select" aria-label={`${item.name} 거래처 지정`} value="" disabled={disabled}
      onClick={(event) => event.stopPropagation()}
      onChange={(event) => (event.target.value === NEW_SUPPLIER ? onAddNew() : event.target.value && onPick(Number(event.target.value)))}>
      <option value="">거래처 지정</option>
      {suppliers.map((supplier) => <option key={supplier.id} value={supplier.id}>{supplier.name}</option>)}
      <option value={NEW_SUPPLIER}>+ 새 거래처 추가</option>
    </select>
  );
}

/** 발주 초안 상세. 행 누르면 AI 근거 펼쳐짐, '대기'일 때만 수정 가능 */
/** 방금 만들거나 갱신한 초안이면 위에 결과 안내 (#93) */
/** 초안 생성 경고 (#141): 휴무일에 단체 주문·행사가 같이 있을 때 등. 서버 message 그대로 + 일정 화면 연결 */
function GenerateWarnings({ warnings, onOpenEvents }: { warnings: DraftGenerateWarning[]; onOpenEvents?: (ids: number[]) => void }) {
  if (!warnings.length) return null;
  return (
    <ul className="draft-generate-warnings" role="alert">{warnings.map((warning) => (
      <li key={`${warning.code}-${warning.eventDate}`}><Icon name="alert" size={16} /><span>{warning.message}</span>
        {onOpenEvents && warning.eventIds.length > 0 && <button type="button" onClick={() => onOpenEvents(warning.eventIds)}>일정 확인</button>}</li>
    ))}</ul>
  );
}

/** 콜드스타트 기준 (#171): 칩 이름, 설명 문구, 계산 근거 한 줄 */
const COLD_START_CHIP: Record<ColdStartMethod, string> = { OWN_AVERAGE: '최근 평균', CATEGORY_AVERAGE: '분류 평균' };
const COLD_START_TEXT: Record<ColdStartMethod, string> = {
  OWN_AVERAGE: '판매 기록이 짧아 이 메뉴의 최근 평균으로 계산',
  CATEGORY_AVERAGE: '새 메뉴라 같은 분류 평균으로 계산',
};
function coldStartDetail(basis: ColdStartBasis) {
  const daily = `하루 ${basis.dailyQty.toLocaleString(undefined, { maximumFractionDigits: 1 })}개`;
  return basis.method === 'OWN_AVERAGE'
    ? `판매 기록 ${basis.historyDays}일 · 최근 평균 ${daily}`
    : `${basis.category ? `'${basis.category}' 분류 ` : ''}메뉴 ${basis.menuCount}개 평균 ${daily}`;
}

/** 추천 근거 한 줄 (#142): "예측 3,580 g + 단체 주문 720 g 반영" (휴무는 −) */
function basisText(item: DraftItem) {
  const basis = item.basis;
  if (!basis?.events.length) return '';
  const amount = (value: number) => `${Math.abs(value).toLocaleString()} ${item.unit}`;
  const parts = basis.events.map((event, index) => {
    const sign = event.effect < 0 ? '− ' : basis.forecast !== null || index > 0 ? '+ ' : '';
    return `${sign}${EVENT_TYPE_LABEL[event.type]} ${amount(event.effect)}`;
  });
  return `${basis.forecast !== null ? `예측 ${amount(basis.forecast)} ` : ''}${parts.join(' ')} 반영`;
}

function GeneratedNotice({ result, onClose, onOpenEvents }: { result: DraftGenerateResult; onClose: () => void; onOpenEvents?: (ids: number[]) => void }) {
  return (
    <div className="draft-generated-notice" role="status">
      <Icon name="sparkle" size={19} />
      <div>
        <strong>{result.created ? 'AI가 새 발주 초안을 만들었어요' : '오늘 대기 중인 초안을 새 예측으로 갱신했어요'}</strong>
        {/* 서버 message는 제목이랑 겹쳐서 여기선 안 씀 (초안이 안 만들어졌을 때만 목록에 그대로 보여줌) */}
        {result.resetCount > 0 && <p>이번 갱신에서 추천이 바뀌어 고친 수량을 초기화한 품목이 {result.resetCount}개 있어요. 아래 표시된 품목을 확인해주세요.</p>}
        {result.skippedMenus.length > 0 && <p className="skipped-menus">예측이 없어 계산에서 빠진 메뉴: {result.skippedMenus.join(', ')}</p>}
        <GenerateWarnings warnings={result.warnings} onOpenEvents={onOpenEvents} />
      </div>
      <button type="button" onClick={onClose} aria-label="안내 닫기"><Icon name="close" size={15} /></button>
    </div>
  );
}

/** 예측 모델 화면 이름 (#122). 모르는 모델은 서버 이름 그대로 */
const DRAFT_MODEL_LABELS: Record<string, string> = { menu_demand_lgbm_global: '글로벌 LightGBM', menu_demand: 'Prophet (이전 모델)' };

/**
 * 초안에 쓴 예측 모델 + 평균 오차(WAPE) (#122, 예전 "예측 신뢰도 %" 자리)
 * 모델은 초안 응답(model_name, #119), 오차는 GET /model-versions?name= 의 활성 버전 metrics.wape (#107)
 * 모델 없으면 둘 다 "-", 오차만 없으면(#112 적재 전, 조회 실패) 오차만 "-"
 */
function DraftModelInfo({ model }: { model: DraftModel | null | undefined }) {
  const name = model?.name ?? null;
  const wape = useAsync(() => (name ? modelVersionsApi.activeWape(name) : Promise.resolve(null)), [name]);
  const wapeText = !name || wape.error ? '-' : !wape.loaded ? '확인 중' : wape.data === null ? '-' : `${(wape.data * 100).toFixed(1)}%`;
  return (
    <div className="draft-model-info">
      <small>예측 모델</small>
      <p><strong>{name ? DRAFT_MODEL_LABELS[name] ?? name : '-'}</strong><i>·</i>평균 오차 <b>{wapeText}</b></p>
      <span>{name ? '평균 오차: 예측이 실제 판매량에서 평균적으로 몇 % 빗나갔는지' : '모델 정보가 없는 초안이에요.'}</span>
    </div>
  );
}

function DraftDetailView({ draftId, generated, onBack, onChanged, onOpenEvents }: { draftId: number; generated?: DraftGenerateResult | null; onBack: () => void; onChanged: () => void; onOpenEvents?: (ids: number[]) => void }) {
  const [generatedNotice, setGeneratedNotice] = useState(generated ?? null);
  const draft = useAsync(() => draftsApi.get(draftId), [draftId]);
  // 거래처 미지정 품목에 바로 지정할 때 쓰는 거래처 목록
  const suppliers = useAsync(() => suppliersApi.list(), []);
  const [assigning, setAssigning] = useState<number | null>(null); // 거래처 지정 중인 초안 품목 id
  const [reverting, setReverting] = useState<number | null>(null); // 이전 수정값으로 되돌리는 중인 초안 품목 id
  const [newSupplierFor, setNewSupplierFor] = useState<DraftItem | null>(null); // 새 거래처 만들어서 지정할 품목
  const [edits, setEdits] = useState<Record<number, number>>({}); // 고친 수량 (승인할 때 저장)
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  // 승인: 고친 수량 먼저 저장하고 승인. 반려: 바로 반려
  const decide = async (current: DraftDetail, status: 'approved' | 'rejected') => {
    setSaving(true);
    setError('');
    try {
      if (status === 'approved') {
        for (const item of current.items) {
          const final = edits[item.id];
          if (final !== undefined && final !== item.final) await draftsApi.updateItem(current.id, item.id, final);
        }
      }
      draft.setData(await draftsApi.decide(current.id, status));
      setEdits({});
      onChanged();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '처리하지 못했어요.');
    } finally {
      setSaving(false);
    }
  };

  /** 미지정 품목에 거래처 지정 → 초안 다시 받아서 보여줌 (고친 최종 수량은 그대로 둠) */
  const assign = async (item: DraftItem, supplierId: number) => {
    setAssigning(item.id);
    setError('');
    try {
      draft.setData(await draftsApi.assignSupplier(draftId, item.productId, supplierId));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '거래처를 지정하지 못했어요.');
    } finally {
      setAssigning(null);
    }
  };

  /**
   * 이전 수정값으로 되돌리기 (#85): 기존 수량 수정 API(PATCH)로 이전 값을 다시 저장 → 서버가 초기화 표시 끔
   * 이 행에서 고치던 값은 버림 (되돌린 값이 최종 수량이 됨)
   */
  const revert = async (item: DraftItem) => {
    if (item.previousAdjusted == null) return;
    setReverting(item.id);
    setError('');
    try {
      draft.setData(await draftsApi.updateItem(draftId, item.id, item.previousAdjusted));
      setEdits((current) => {
        const { [item.id]: _dropped, ...rest } = current;
        return rest;
      });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '이전 수정값으로 되돌리지 못했어요.');
    } finally {
      setReverting(null);
    }
  };

  const supplierCreated = (supplier: Supplier) => {
    suppliers.setData((list) => [...list, supplier]);
    if (!suppliers.data) suppliers.reload();
    const target = newSupplierFor;
    setNewSupplierFor(null);
    if (target) void assign(target, supplier.id);
  };

  return (
    <div className="content draft-detail-page">
      <section className="draft-detail-heading">
        <button onClick={onBack}><Icon name="arrow" size={18} /> 목록으로</button>
      </section>
      <AsyncView state={draft}>
        {(current) => {
          const editable = current.status === 'pending';
          const finalOf = (itemId: number, saved: number) => edits[itemId] ?? saved;
          // 금액 = 최종 수량 ÷ 묶음 단위 × 묶음 단가 (서버 계산과 같음). 단가 있는 품목만 더하고, 하나도 없으면 "-"
          const amounts = current.items.flatMap((item) => (item.price === null ? [] : [Math.round((finalOf(item.id, item.final) / (item.packSize || 1)) * item.price)]));
          const total = amounts.length ? amounts.reduce((sum, amount) => sum + amount, 0) : null;
          const changedCount = current.items.filter((item) => finalOf(item.id, item.final) !== item.recommended).length;
          // 거래처 미지정 품목은 발주를 보낼 곳이 없음 → 대기 중이면 승인 전에 지정하게 함
          // TODO(#65): 서버가 거래처별로 발주를 나누면 미지정 품목 제외 규칙 맞추기. 지금은 서버가 미지정도 발주 1건에 넣음
          const unassigned = current.items.filter((item) => !item.supplier);
          const blocked = editable && unassigned.length > 0;
          // 추천이 바뀌어 사장님 수정값이 초기화된 품목 (#85)
          // 지금 다시 고치는 중이거나, 이미 이전 값과 같으면(되돌림 후 서버가 표시를 안 끈 경우) 빼고
          const isReset = (item: DraftItem) => !!item.adjustmentReset && item.previousAdjusted != null && edits[item.id] === undefined && item.final !== item.previousAdjusted;
          const resetItems = current.items.filter(isReset);
          return <>
            <div className="draft-title-line">
              <div><h1>{formatDate(dateOf(current))} 발주 초안</h1><p>{current.targetDate ? `${formatWeekday(current.targetDate)} 입고 예정 · ` : ''}AI가 {formatRelative(current.createdAt)}에 생성했어요.</p></div>
              <DraftStatusBadge status={current.status} />
            </div>
            {generatedNotice && <GeneratedNotice result={generatedNotice} onClose={() => setGeneratedNotice(null)} onOpenEvents={onOpenEvents} />}
            <div className="draft-ai-notice"><span><Icon name="sparkle" size={20} /></span><div><strong>예상 수요를 분석한 발주 초안이에요</strong><p>판매 추세·요일과 현재 재고를 함께 분석했습니다. 최종 수량을 확인하고 승인해주세요.</p></div><DraftModelInfo model={current.model} /></div>
            {resetItems.length > 0 && (
              <div className="draft-reset-notice" role="status">
                <Icon name="refresh" size={18} />
                <div><strong>AI 추천이 바뀌어 고친 수량을 초기화한 품목이 {resetItems.length}개 있어요</strong>
                  <p>{editable ? '새 추천 수량으로 바뀌었어요. 예전 수량이 맞으면 품목 아래 "이전 수정값으로 되돌리기"를 눌러주세요.' : '이 초안은 새 추천 수량으로 처리됐어요.'}</p></div>
              </div>
            )}
            {blocked && (
              <div className="draft-unassigned-notice" role="alert">
                <Icon name="alert" size={19} />
                <div><strong>거래처를 지정해야 발주할 수 있어요</strong><p>거래처 미지정 품목 {unassigned.length}개: {unassigned.map((item) => item.name).join(', ')}. 아래 표의 거래처 칸에서 바로 지정할 수 있어요.</p></div>
              </div>
            )}
            <section className="draft-detail-card">
              <div className="draft-table-heading"><div><h2>추천 품목</h2><span>총 {current.items.length}개 품목</span></div><p><i /> 행을 클릭하면 AI 예측 근거를 볼 수 있어요.</p></div>
              {current.items.length === 0 ? <EmptyState icon="draft" title="추천할 품목이 없어요" description="지금 재고로 충분해서 이번에는 발주할 품목이 없어요." /> : (
                <table className="draft-detail-table">
                  <thead><tr><th>품목명</th><th className="right">현재고</th><th className="right">예측 수요</th><th className="right">추천 수량</th><th className="right">최종 수량</th><th>단위</th><th>거래처</th><th /></tr></thead>
                  <tbody>{current.items.map((item) => {
                    const final = finalOf(item.id, item.final);
                    const changed = final !== item.recommended;
                    const expanded = expandedId === item.id;
                    const reset = isReset(item);
                    return (
                      <Fragment key={item.id}>
                        <tr className={`draft-item-row ${expanded ? 'expanded' : ''} ${!item.supplier ? 'unassigned-row' : ''} ${reset ? 'reset-row' : ''}`} onClick={() => setExpandedId(expanded ? null : item.id)}>
                          <td><div className="inventory-name"><span>{item.name.slice(0, 1)}</span><div><strong>{item.name}</strong><small>{item.detail}</small>
                            {/* 매장 일정이 반영된 품목 (#142) */}
                            {item.basis?.events.map((event) => <em key={`${event.type}-${event.eventDate}-${event.label}`} className={`event-basis-chip event-type-${event.type}`}>{EVENT_TYPE_LABEL[event.type]} {event.effect < 0 ? '−' : '+'}{Math.abs(event.effect).toLocaleString()} {item.unit}</em>)}
                            {/* 콜드스타트로 계산한 메뉴가 들어간 품목 (#171), 방식별로 칩 1개 */}
                            {[...new Set(item.coldStart?.map((basis) => basis.method))].map((method) => <em key={method} className={`event-basis-chip cold-start-chip cold-start-${method}`} title={COLD_START_TEXT[method]}>{COLD_START_CHIP[method]}</em>)}</div></div></td>
                          <td className="right">{qty(item.stock, item.unit)}</td>
                          <td className="right"><strong>{qty(item.demand, item.unit)}</strong></td>
                          <td className="right recommended-qty"><Icon name="sparkle" size={14} /> {item.recommended.toLocaleString()} {item.unit}</td>
                          {/* 수량 칸 누를 때 행 안 접히게 막음 */}
                          <td className="right" onClick={(event) => event.stopPropagation()}>
                            <div className={`final-qty-input ${changed ? 'changed' : ''}`}><input type="number" min="0" step="1" value={final} disabled={!editable || saving} onChange={(event) => setEdits((current) => ({ ...current, [item.id]: Number(event.target.value) }))} /><span>{item.unit}</span></div>
                            {changed && <small className="changed-label">추천값에서 변경됨</small>}
                          </td>
                          <td>{item.unit}</td>
                          <td onClick={(event) => event.stopPropagation()}>{item.supplier ? <span className="supplier-name"><i />{item.supplier}</span>
                            : editable ? (assigning === item.id ? <span className="draft-supplier-saving">지정 중...</span>
                              : <SupplierPicker item={item} suppliers={suppliers.data ?? []} disabled={saving || assigning !== null} onPick={(supplierId) => void assign(item, supplierId)} onAddNew={() => setNewSupplierFor(item)} />)
                            : <StatusBadge tone="warning">미지정</StatusBadge>}</td>
                          <td><button className="expand-button" aria-label="AI 예측 근거 보기"><Icon name="chevron" size={17} /></button></td>
                        </tr>
                        {/* 수정값 초기화 안내 줄 (#85): 이전 수정값 → 새 추천값 + 되돌리기 */}
                        {reset && item.previousAdjusted != null && <tr className="reset-strip-row"><td colSpan={8}>
                          <div className="reset-strip">
                            <span className="reset-badge"><Icon name="refresh" size={14} /> 추천이 바뀌어 수정값을 초기화했어요</span>
                            <span className="reset-values">이전 수정값 <b>{item.previousAdjusted.toLocaleString()} {item.unit}</b><Icon name="arrow" size={14} />추천 <strong>{item.recommended.toLocaleString()} {item.unit}</strong></span>
                            {editable && <button type="button" className="reset-revert-button" disabled={saving || reverting !== null || assigning !== null} onClick={() => void revert(item)}>
                              {reverting === item.id ? '되돌리는 중...' : `이전 수정값(${item.previousAdjusted.toLocaleString()} ${item.unit})으로 되돌리기`}
                            </button>}
                          </div>
                        </td></tr>}
                        {expanded && <tr className="prediction-row"><td colSpan={8}>
                          <div className="prediction-panel">
                            <div className="prediction-panel-title"><span><Icon name="sparkle" size={17} /></span><div><strong>AI 예측 근거</strong>{item.demand !== null && <p>{item.name}의 예측 수요는 <b>{item.demand} {item.unit}</b>이에요.</p>}</div></div>
                            {!!item.basis?.events.length && <div className="event-basis">
                              <p className="event-basis-formula"><Icon name="calendar" size={15} />{basisText(item)}</p>
                              <ul>{item.basis.events.map((event) => <li key={`${event.type}-${event.eventDate}-${event.label}`}>{event.label}</li>)}</ul>
                            </div>}
                            {!!item.coldStart?.length && <div className="event-basis cold-start-basis">
                              <p className="event-basis-formula"><Icon name="alert" size={15} />판매 기록이 짧은 메뉴는 AI 예측 대신 최근 판매 평균으로 계산했어요</p>
                              <ul>{item.coldStart.map((basis) => <li key={basis.menuId}><b>{basis.menuName}</b>: {COLD_START_TEXT[basis.method]} ({coldStartDetail(basis)})</li>)}</ul>
                            </div>}
                            {item.reason && <p className="prediction-empty">{item.reason}</p>}
                            {item.factors.length === 0 ? !item.reason && <p className="prediction-empty">이 품목은 표시할 근거가 없어요.</p> : (
                              <div className="factor-list">{item.factors.map((factor) => (
                                <div key={factor.label} className={factor.value < 0 ? 'negative' : ''}>
                                  <div className="factor-label"><strong>{factor.label}</strong><span>{factor.value > 0 ? '+' : ''}{factor.value}%</span></div>
                                  {/* 막대 길이 = 영향% × 3.2 (최대 82%) */}
                                  <div className="factor-bar"><i style={{ width: `${Math.min(Math.abs(factor.value) * 3.2, 82)}%` }} /></div>
                                  <small>{factor.detail}</small>
                                </div>
                              ))}</div>
                            )}
                            {/* TODO: 실제 공식엔 안전재고, 입고예정도 들어감. 여기 표시랑 계산 안 맞아 보일 수 있음 */}
                            {item.stock !== null && item.demand !== null && <div className="prediction-formula"><span>현재고</span><b>{item.stock}</b><Icon name="arrow" size={14} /><span>예측 수요</span><b>{item.demand}</b><Icon name="arrow" size={14} /><span>추천 수량</span><strong>{item.recommended} {item.unit}</strong></div>}
                          </div>
                        </td></tr>}
                      </Fragment>
                    );
                  })}</tbody>
                </table>
              )}
            </section>
            <div className="draft-bottom-bar">
              {error && <p className="form-error"><Icon name="alert" size={16} />{error}</p>}
              <div className="draft-total-info"><span>총 예상 발주 금액<small>{current.status === 'expired' ? '만료된 초안은 수정·승인할 수 없어요' : blocked ? `거래처 미지정 품목 ${unassigned.length}개를 먼저 지정해주세요` : changedCount > 0 ? `${changedCount}개 품목 수량 변경됨` : '모든 추천 수량을 확인해주세요'}</small></span><strong>{formatWon(total)} {total !== null && <small>원</small>}</strong></div>
              {editable
                ? <div className="draft-decision-buttons"><button disabled={saving || reverting !== null} onClick={() => void decide(current, 'rejected')}>반려</button><button disabled={saving || current.items.length === 0 || blocked || assigning !== null || reverting !== null} title={blocked ? '거래처 미지정 품목을 먼저 지정해주세요' : undefined} onClick={() => void decide(current, 'approved')}><Icon name="check" size={18} /> {saving ? '처리 중...' : '승인하고 발주하기'}</button></div>
                : current.status === 'expired'
                  // 만료: 승인·반려·수량 수정 불가 (서버도 409). 새 초안 만들라고 안내
                  ? <div className="decision-complete expired"><Icon name="alert" size={19} /><span>날짜가 지나 <strong>만료</strong>된 초안이에요. 새 초안을 만들어 주세요.</span></div>
                  : <div className="decision-complete"><Icon name={current.status === 'approved' ? 'check' : 'alert'} size={19} /><span>이 초안은 <strong>{DRAFT_STATUS_LABEL[current.status]}</strong> 처리되었습니다.</span></div>}
            </div>
          </>;
        }}
      </AsyncView>
      {newSupplierFor && <SupplierModal supplier={null} existing={suppliers.data ?? []} onClose={() => setNewSupplierFor(null)} onSaved={supplierCreated} />}
    </div>
  );
}

const FILTERS = ['all', 'pending', 'approved', 'rejected', 'expired'] as const;
type Filter = (typeof FILTERS)[number];

/** 발주 초안 목록. 카드 누르면 상세로 바뀜 */
/** onOpenEvents: 초안 생성 경고에서 "일정 확인" 누르면 매장 일정 화면으로 (#142) */
export function DraftsPage({ onChanged, onOpenEvents }: { onChanged?: () => void; onOpenEvents?: (ids: number[]) => void }) {
  // 만료된 초안은 목록에서 뺌
  const drafts = useAsync(() => draftsApi.list(), []); // 만료 초안도 보여줌 (#79/#130)
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [filter, setFilter] = useState<Filter>('all');
  // AI 초안 새로 만들기 (#93)
  const [confirming, setConfirming] = useState(false); // 대기 초안이 있을 때 갱신 확인 창
  const [generating, setGenerating] = useState(false);
  const [generated, setGenerated] = useState<DraftGenerateResult | null>(null); // 상세로 넘겨서 결과 안내
  const [generateNotice, setGenerateNotice] = useState<{ tone: 'info' | 'error'; text: string; warnings?: DraftGenerateWarning[] } | null>(null); // 목록에 띄우는 안내

  const hasPending = (drafts.data ?? []).some((draft) => draft.status === 'pending');

  const generate = async () => {
    setConfirming(false);
    setGenerating(true);
    setGenerateNotice(null);
    try {
      const result = await draftsApi.generate();
      drafts.reload();
      onChanged?.(); // 사이드바 대기 배지
      if (result.draftId !== null) {
        setGenerated(result);
        setSelectedId(result.draftId); // 만든(갱신한) 초안 상세로 이동
      } else {
        // 부족한 재료가 없어서 만들 초안이 없음 → 서버 메시지 그대로
        setGenerateNotice({ tone: 'info', text: result.message + (result.skippedMenus.length ? ` (예측이 없어 빠진 메뉴: ${result.skippedMenus.join(', ')})` : ''), warnings: result.warnings });
      }
    } catch (reason) {
      setGenerateNotice({ tone: 'error', text: reason instanceof Error ? reason.message : '초안을 만들지 못했어요.' });
    } finally {
      setGenerating(false);
    }
  };

  if (selectedId !== null) {
    return <DraftDetailView key={selectedId} draftId={selectedId} generated={generated} onOpenEvents={onOpenEvents}
      onBack={() => { setSelectedId(null); setGenerated(null); }} onChanged={() => { drafts.reload(); onChanged?.(); }} />;
  }

  const generateButton = (
    <button className="add-item-button" disabled={generating || drafts.loading} onClick={() => (hasPending ? setConfirming(true) : void generate())}>
      <Icon name="sparkle" size={18} /> {generating ? 'AI가 초안을 만드는 중...' : 'AI 초안 새로 만들기'}
    </button>
  );

  return (
    <div className="content drafts-page">
      <PageHeading title="발주 초안" description="매일 오전 6시에 AI가 만든 발주 수량을 확인하고 승인하세요." action={generateButton} />
      {generateNotice && (
        <div className={`draft-generate-result ${generateNotice.tone}`} role={generateNotice.tone === 'error' ? 'alert' : 'status'}>
          <Icon name={generateNotice.tone === 'error' ? 'alert' : 'check'} size={18} /><span>{generateNotice.text}</span>
          <button type="button" onClick={() => setGenerateNotice(null)} aria-label="안내 닫기"><Icon name="close" size={15} /></button>
        </div>
      )}
      {generateNotice?.warnings && <GenerateWarnings warnings={generateNotice.warnings} onOpenEvents={onOpenEvents} />}
      {confirming && (
        <div className="inventory-modal-layer" role="presentation">
          <button type="button" className="inventory-modal-backdrop" aria-label="닫기" onClick={() => setConfirming(false)} />
          <section className="inventory-modal" role="alertdialog" aria-modal="true" aria-labelledby="generate-confirm-title">
            <div className="inventory-modal-header">
              <div className="modal-icon"><Icon name="refresh" size={22} /></div>
              <div><h2 id="generate-confirm-title">대기 중인 초안을 갱신할까요?</h2><p>오늘 대기 중인 초안이 있어서 새로 만들지 않고 새 예측으로 갱신해요.</p></div>
              <button type="button" aria-label="닫기" onClick={() => setConfirming(false)}><Icon name="close" size={20} /></button>
            </div>
            <div className="supplier-delete-body">
              <div className="stock-preview"><span>추천 수량이 그대로인 품목은 고친 수량이 그대로 남아요.<br />추천이 바뀐 품목은 <b>고친 수량이 초기화</b>돼요. 상세에서 이전 값으로 되돌릴 수 있어요.</span></div>
              <div className="inventory-modal-actions"><button type="button" onClick={() => setConfirming(false)}>취소</button><button type="button" className="generate-submit" onClick={() => void generate()}>새 예측으로 갱신하기</button></div>
            </div>
          </section>
        </div>
      )}
      <AsyncView state={drafts} isEmpty={(list) => list.length === 0}
        empty={<EmptyState icon="draft" title="아직 만들어진 발주 초안이 없어요" description="'AI 초안 새로 만들기'를 누르면 판매 예측과 현재 재고로 발주 초안을 만들어요."
          action={<button type="button" disabled={generating} onClick={() => void generate()}><Icon name="sparkle" size={16} /> {generating ? '만드는 중...' : 'AI 초안 새로 만들기'}</button>} />}>
        {(list) => {
          const countOf = (status: DraftStatus) => list.filter((draft) => draft.status === status).length;
          const visible = filter === 'all' ? list : list.filter((draft) => draft.status === filter);
          return <>
            <section className="draft-list-summary">
              <div><span><Icon name="draft" size={22} /></span><p>확인할 초안<strong>{countOf('pending')}<small>건</small></strong></p></div>
              {/* TODO: 마감시간 거래처마다 다름 */}
              {countOf('pending') > 0 && <p><Icon name="sparkle" size={17} /> 오늘 발주 초안이 준비됐어요. <b>오후 2시 전</b>에 승인하면 내일 입고돼요.</p>}
            </section>
            <div className="draft-filter">{FILTERS.map((value) => (
              <button key={value} className={filter === value ? 'active' : ''} onClick={() => setFilter(value)}>
                {value === 'all' ? '전체' : DRAFT_STATUS_LABEL[value]}<span>{value === 'all' ? list.length : countOf(value)}</span>
              </button>
            ))}</div>
            <section className="draft-cards">
              {visible.length === 0 && <EmptyState icon="draft" title="해당 상태의 초안이 없어요" description="다른 상태를 골라보세요." action={<button type="button" onClick={() => setFilter('all')}>전체 초안 보기</button>} />}
              {visible.map((draft) => <article key={draft.id} className={`draft-card draft-${DRAFT_STATUS_LABEL[draft.status]}`}>
                <div className="draft-date"><span>{formatDayOfMonth(dateOf(draft))}</span><p><strong>{formatDate(dateOf(draft))}</strong><small>{draft.targetDate ? `${formatWeekday(draft.targetDate)} 입고 · ` : ''}{formatRelative(draft.createdAt)} 생성</small>
                  {draft.status === 'pending' && !!draft.resetCount && <em className="reset-chip"><Icon name="refresh" size={12} /> 수정값 초기화 {draft.resetCount}개</em>}</p></div>
                <div className="draft-card-stat"><span>품목 수</span><strong>{draft.itemCount}<small>개</small></strong></div>
                <div className="draft-card-stat amount-stat"><span>예상 발주 금액</span><strong>{formatWon(draft.amount)}{draft.amount !== null && <small>원</small>}</strong></div>
                <DraftStatusBadge status={draft.status} />
                <button className="draft-open" onClick={() => setSelectedId(draft.id)}>{draft.status === 'pending' ? '확인하고 승인하기' : '상세 보기'}<Icon name="chevron" size={17} /></button>
              </article>)}
            </section>
          </>;
        }}
      </AsyncView>
    </div>
  );
}
