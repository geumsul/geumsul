import { useEffect, useRef, useState } from 'react';
import { menuAliasesApi, menusApi, salesApi } from '../api';
import type { Menu, MenuSuggestion, SalesUploadColumns, SalesUploadPreview, SalesUploadResult, StockShortageWarning, UnmatchedMenu } from '../types';
import { useAsync } from '../hooks/useAsync';
import { formatDateTime } from '../utils/format';
import { Icon } from '../components/Icon';
import { PageHeading } from '../components/PageHeading';
import { StatusBadge } from '../components/StatusBadge';
import { AsyncView, EmptyState } from '../components/StateView';
import './SalesUploadPage.css';

const ACCEPT = '.csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';

/** 열 고르기 항목 (#173). 서버 date_column / menu_column / quantity_column */
const COLUMN_FIELDS: { key: keyof SalesUploadColumns; label: string; hint: string }[] = [
  { key: 'dateColumn', label: '판매일자', hint: '예: 2026-12-01' },
  { key: 'menuColumn', label: '메뉴명', hint: '메뉴·레시피에 등록된 이름' },
  { key: 'quantityColumn', label: '판매수량', hint: '잔(개) 수' },
];

/** 고른 열 중 자동 추천과 다른 것만 보냄. 같으면 null → 서버가 기존 열 이름으로 자동 (CSV 업로드는 예전과 같은 요청) */
const changedColumns = (picked: SalesUploadColumns, suggested: SalesUploadColumns): SalesUploadColumns => ({
  dateColumn: picked.dateColumn !== suggested.dateColumn ? picked.dateColumn : null,
  menuColumn: picked.menuColumn !== suggested.menuColumn ? picked.menuColumn : null,
  quantityColumn: picked.quantityColumn !== suggested.quantityColumn ? picked.quantityColumn : null,
});

/** 미리보기 표 + 열 3개 고르기 (#173) */
function ColumnPicker({ preview, columns, onChange, onUpload, onCancel, uploading }: {
  preview: SalesUploadPreview;
  columns: SalesUploadColumns;
  onChange: (columns: SalesUploadColumns) => void;
  onUpload: () => void;
  onCancel: () => void;
  uploading: boolean;
}) {
  const picked = COLUMN_FIELDS.map(({ key }) => columns[key]);
  const missing = COLUMN_FIELDS.filter(({ key }) => !columns[key]).map(({ label }) => label);
  const duplicated = picked.some((name, index) => name && picked.indexOf(name) !== index);
  const problem = missing.length ? `${missing.join(', ')} 열을 골라주세요.` : duplicated ? '같은 열을 두 항목에 고를 수 없어요.' : '';
  const roleOf = (column: string) => COLUMN_FIELDS.find(({ key }) => columns[key] === column)?.label;

  return (
    <div className="column-picker">
      <div className="column-picker-heading">
        <div>
          <strong>{preview.fileName}</strong>
          <p>{preview.sheetName ? `첫 시트 '${preview.sheetName}' · ` : ''}데이터 {preview.totalRows.toLocaleString()}줄 중 앞 {preview.rows.length}줄</p>
        </div>
        <button type="button" className="column-picker-cancel" onClick={onCancel} disabled={uploading}>다른 파일 고르기</button>
      </div>

      <div className="column-picker-fields">
        {COLUMN_FIELDS.map(({ key, label, hint }) => (
          <label key={key}>
            <span>{label} 열 {preview.suggested[key] && columns[key] === preview.suggested[key] && <em>자동</em>}</span>
            <select value={columns[key] ?? ''} onChange={(event) => onChange({ ...columns, [key]: event.target.value || null })} disabled={uploading}>
              <option value="">열 고르기</option>
              {preview.columns.map((column, index) => column && <option key={`${column}-${index}`} value={column}>{column}</option>)}
            </select>
            <small>{hint}</small>
          </label>
        ))}
      </div>

      <div className="column-preview-scroll">
        <table className="column-preview-table">
          <thead>
            <tr>{preview.columns.map((column, index) => {
              const role = roleOf(column);
              return <th key={`${column}-${index}`} className={role ? 'picked' : ''}>{column || '(이름 없음)'}{role && <span>{role}</span>}</th>;
            })}</tr>
          </thead>
          <tbody>{preview.rows.map((row, rowIndex) => (
            <tr key={rowIndex}>{row.map((cell, index) => <td key={index} className={roleOf(preview.columns[index]) ? 'picked' : ''}>{cell}</td>)}</tr>
          ))}</tbody>
        </table>
      </div>

      <div className="column-picker-actions">
        {problem && <p className="form-error"><Icon name="alert" size={16} />{problem}</p>}
        <button type="button" className="add-item-button" onClick={onUpload} disabled={Boolean(problem) || uploading}>
          <Icon name="upload" size={17} /> {uploading ? '올리는 중...' : `${preview.totalRows.toLocaleString()}줄 업로드`}
        </button>
      </div>
    </div>
  );
}

/** CSV 양식 다운로드. BOM은 엑셀 한글 깨짐 방지용 */
function downloadTemplate() {
  const url = URL.createObjectURL(new Blob([`﻿${salesApi.template()}`], { type: 'text/csv;charset=utf-8' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = 'OrderFit_메뉴판매_양식.csv';
  link.click();
  URL.revokeObjectURL(url);
}

const METHOD_LABEL: Record<MenuSuggestion['method'], string> = { ai: 'AI 추천', similarity: '비슷한 이름' };
const rowsText = (rows: number[]) => (rows.length > 3 ? `${rows.slice(0, 3).join(', ')}행 외 ${rows.length - 3}줄` : `${rows.join(', ')}행`);

/**
 * 못 찾은 메뉴 이름 연결 (#174)
 * 추천(AI/비슷한 이름)을 기본값으로 보여주고, 사장님이 확인하거나 다른 메뉴를 골라야 저장됨 (자동 저장 X)
 * 저장하면 같은 파일을 같은 열로 다시 올림 (서버는 한 줄이라도 틀리면 전체 저장 안 해서, 파일째 다시 처리)
 */
function UnmatchedPanel({ unmatched, onSaved }: { unmatched: UnmatchedMenu[]; onSaved: () => Promise<void> }) {
  const [menus, setMenus] = useState<Menu[]>([]);
  const [suggestions, setSuggestions] = useState<Record<string, MenuSuggestion>>({});
  const [choices, setChoices] = useState<Record<string, number | ''>>({});
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let alive = true;
    Promise.all([menusApi.list(), menuAliasesApi.suggest(unmatched.map((entry) => entry.name))])
      .then(([menuList, list]) => {
        if (!alive) return;
        setMenus(menuList);
        setSuggestions(Object.fromEntries(list.map((entry) => [entry.name, entry])));
        setChoices(Object.fromEntries(list.map((entry) => [entry.name, entry.menuId ?? ''])));
      })
      .catch((reason) => alive && setError(reason instanceof Error ? reason.message : '추천을 불러오지 못했어요. 메뉴를 직접 골라주세요.'))
      .finally(() => alive && setLoading(false));
    return () => { alive = false; };
  }, [unmatched]);

  const chosen = unmatched.filter((entry) => choices[entry.name] !== '' && choices[entry.name] !== undefined);

  const save = async () => {
    setSaving(true);
    setError('');
    try {
      await menuAliasesApi.save(chosen.map((entry) => ({ alias: entry.name, menuId: Number(choices[entry.name]) })));
      await onSaved();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '저장하지 못했어요.');
      setSaving(false);
    }
  };

  return (
    <div className="unmatched-box">
      <div className="unmatched-title">
        <div><Icon name="coffee" size={17} /><strong>메뉴 이름 연결</strong><span>{unmatched.length}개</span></div>
        <p>POS 메뉴 이름이 내 메뉴와 달라요. 어느 메뉴인지 확인하면 다음부터 자동으로 연결돼요.</p>
      </div>
      <table className="unmatched-table">
        <thead><tr><th>POS 메뉴 이름</th><th className="right">판매수량</th><th>연결할 메뉴</th><th>추천 이유</th></tr></thead>
        <tbody>{unmatched.map((entry) => {
          const suggestion = suggestions[entry.name];
          return (
            <tr key={entry.name}>
              <td><strong>{entry.name}</strong><small>{rowsText(entry.rows)}</small></td>
              <td className="right">{entry.quantity.toLocaleString()}</td>
              <td>
                <select aria-label={`${entry.name} 연결할 메뉴`} value={choices[entry.name] ?? ''} disabled={loading || saving}
                  onChange={(event) => setChoices({ ...choices, [entry.name]: event.target.value ? Number(event.target.value) : '' })}>
                  <option value="">{loading ? '추천 불러오는 중...' : '연결 안 함'}</option>
                  {menus.map((menu) => <option key={menu.id} value={menu.id}>{menu.name}{menu.category ? ` (${menu.category})` : ''}</option>)}
                </select>
              </td>
              <td>
                {suggestion && (suggestion.menuId
                  ? <><span className={`method-badge ${suggestion.method}`}>{METHOD_LABEL[suggestion.method]}</span>{choices[entry.name] !== suggestion.menuId && <em className="changed-note">직접 고름</em>}<small>{suggestion.reason}</small></>
                  : <small>{suggestion.reason}</small>)}
              </td>
            </tr>
          );
        })}</tbody>
      </table>
      <div className="unmatched-actions">
        {error && <p className="form-error"><Icon name="alert" size={16} />{error}</p>}
        <small>{chosen.length}개 연결 · AI 추천도 확인해야 저장돼요</small>
        <button type="button" className="add-item-button" disabled={loading || saving || chosen.length === 0} onClick={() => void save()}>
          <Icon name="check" size={17} /> {saving ? '저장하고 다시 올리는 중...' : '연결 저장하고 다시 올리기'}
        </button>
      </div>
    </div>
  );
}

/** 재고 기록 부족 경고 (#185): 판매는 저장됐고, 이 재료 재고는 0으로 맞춤 → 실사로 맞추라고 안내 */
function StockWarnings({ warnings, onOpenInventory }: { warnings: StockShortageWarning[]; onOpenInventory?: () => void }) {
  const amount = (value: number, unit: string) => `${value.toLocaleString()} ${unit}`;
  return (
    <div className="stock-warning-box" role="alert">
      <ul>{warnings.map((warning) => (
        <li key={warning.productId}><Icon name="alert" size={16} />
          <span><strong>{warning.productName} 재고 기록이 실제보다 적어요. 재고 화면에서 실사로 맞춰주세요.</strong>
            <small>기록상 재고 {amount(warning.recordedStock, warning.unit)} · 이번 판매에 필요 {amount(warning.required, warning.unit)} · 부족 {amount(warning.shortage, warning.unit)} → 재고를 0으로 맞췄어요</small></span>
        </li>
      ))}</ul>
      {onOpenInventory && <button type="button" onClick={onOpenInventory}>재고 화면으로 가기 <Icon name="chevron" size={15} /></button>}
    </div>
  );
}

/** 업로드 결과 카드. 못 찾은 메뉴 이름이 있으면 연결 패널 (#174), 재고 기록 부족이면 경고 (#185) */
function UploadResult({ result, onReprocess, onOpenInventory }: { result: SalesUploadResult; onReprocess?: () => Promise<void>; onOpenInventory?: () => void }) {
  return (
    <section className="upload-result-card">
      <div className="result-heading">
        <div><span className="result-file-icon"><Icon name="items" size={22} /></span><div><h2>업로드 결과</h2><p>{result.fileName} · 방금 전</p></div></div>
        <StatusBadge tone={result.rejected ? 'warning' : 'success'}>{result.rejected ? '업로드 실패' : '모두 저장됨'}</StatusBadge>
      </div>
      <div className="result-summary">
        <div><span className="summary-icon total-icon"><Icon name="items" size={20} /></span><p>전체 행<strong>{result.total} <small>건</small></strong></p></div>
        <div><span className="summary-icon success-icon"><Icon name="check" size={20} /></span><p>저장됨<strong>{result.success} <small>건</small></strong></p></div>
        <div><span className="summary-icon failure-icon"><Icon name="alert" size={20} /></span><p>오류 행<strong>{result.failed} <small>건</small></strong></p></div>
      </div>
      {!result.rejected && result.warnings.length > 0 && <StockWarnings warnings={result.warnings} onOpenInventory={onOpenInventory} />}
      {result.rejected && (
        <p className="upload-rejected-note"><Icon name="alert" size={16} />한 줄이라도 틀리면 파일 전체가 저장되지 않아요. 아래 행을 고친 뒤 파일을 다시 올려주세요.</p>
      )}
      {result.rejected && result.unmatched.length > 0 && onReprocess && (
        <UnmatchedPanel key={result.id} unmatched={result.unmatched} onSaved={onReprocess} />
      )}
      {result.failures.length > 0 && (
        <div className="failure-box">
          <div className="failure-title"><div><Icon name="alert" size={17} /><strong>고쳐야 할 행</strong><span>{result.failures.length}건</span></div><p>엑셀이나 메모장에서 이 행들을 고치고 파일 전체를 다시 올려주세요.</p></div>
          <table className="failure-table">
            <thead><tr><th>행 번호</th><th>입력 내용</th><th>실패 사유</th></tr></thead>
            <tbody>
              {result.failures.map((failure) => (
                <tr key={failure.row}><td><strong>{failure.row}행</strong></td><td>{failure.content || '(빈 값)'}</td><td><span>{failure.reason}</span>{failure.hint && <small>{failure.hint}</small>}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

/** 판매 데이터 업로드. onOpenInventory: 재고 부족 경고의 "재고 화면으로 가기" (#185) */
export function SalesUploadPage({ onOpenInventory }: { onOpenInventory?: () => void }) {
  const history = useAsync(() => salesApi.history(), []);
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [reading, setReading] = useState<string | null>(null); // 미리보기 읽는 중인 파일 이름
  const [pending, setPending] = useState<{ file: File; preview: SalesUploadPreview; columns: SalesUploadColumns } | null>(null); // 열 고르는 중 (#173)
  const [uploading, setUploading] = useState(false);
  const [result, setResult] = useState<SalesUploadResult | null>(null);
  const [lastSent, setLastSent] = useState<{ file: File; columns: SalesUploadColumns } | null>(null); // 다시 처리용 (#174)
  const [uploadError, setUploadError] = useState('');

  /** 파일 고르기 → 미리보기 (저장 안 함). 열 기본값은 서버 자동 추천 */
  const processFile = async (file?: File) => {
    if (!file) return;
    setReading(file.name);
    setPending(null);
    setResult(null);
    setUploadError('');
    try {
      const preview = await salesApi.preview(file);
      setPending({ file, preview, columns: preview.suggested });
    } catch (reason) {
      setUploadError(reason instanceof Error ? reason.message : '파일을 읽지 못했어요.');
    } finally {
      setReading(null);
      if (inputRef.current) inputRef.current.value = ''; // 같은 파일 다시 고를 수 있게
    }
  };

  /** 메뉴 이름 연결 저장 뒤 같은 파일·같은 열로 다시 처리 (#174). 실패하면 패널이 에러를 보여줌 */
  const reprocess = async () => {
    if (!lastSent) return;
    const uploaded = await salesApi.upload(lastSent.file, lastSent.columns);
    setResult(uploaded);
    history.reload();
  };

  /** 고른 열로 업로드 */
  const uploadPending = async () => {
    if (!pending) return;
    setUploading(true);
    setUploadError('');
    try {
      const sent = { file: pending.file, columns: changedColumns(pending.columns, pending.preview.suggested) };
      const uploaded = await salesApi.upload(sent.file, sent.columns);
      setResult(uploaded);
      setLastSent(sent);
      setPending(null);
      history.reload();
    } catch (reason) {
      setUploadError(reason instanceof Error ? reason.message : '업로드하지 못했어요.'); // 열을 다시 고를 수 있게 미리보기는 남김
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="content sales-upload-page">
      <PageHeading title="판매 데이터 업로드" description="메뉴별 판매 수량을 올리면 레시피로 재료 사용량을 계산해서 AI가 발주량을 예측해요." />

      <section className="upload-card">
        <div className="upload-card-heading">
          <div><h2>메뉴 판매 파일 업로드</h2><p>하루 영업이 끝난 뒤 POS에서 받은 메뉴별 판매 수량(CSV·엑셀)을 올려주세요.</p></div>
          <button onClick={downloadTemplate}><Icon name="upload" size={17} /> CSV 양식 다운로드</button>
        </div>
        {pending ? (
          <ColumnPicker
            preview={pending.preview}
            columns={pending.columns}
            onChange={(columns) => setPending({ ...pending, columns })}
            onUpload={() => void uploadPending()}
            onCancel={() => { setPending(null); setUploadError(''); }}
            uploading={uploading}
          />
        ) : (
          <div
            className={`drop-zone ${dragging ? 'dragging' : ''} ${reading ? 'uploading' : ''}`}
            onDragOver={(event) => { event.preventDefault(); setDragging(true); }}
            onDragLeave={() => setDragging(false)}
            onDrop={(event) => { event.preventDefault(); setDragging(false); void processFile(event.dataTransfer.files[0]); }}
            onClick={() => !reading && inputRef.current?.click()}
          >
            <input ref={inputRef} type="file" accept={ACCEPT} onChange={(event) => void processFile(event.target.files?.[0])} />
            <div className="drop-icon"><Icon name="upload" size={27} /></div>
            {reading
              ? <><strong>파일을 읽고 있어요...</strong><p>{reading}</p><div className="upload-progress"><i /></div></>
              : <><strong>CSV·엑셀 파일을 여기에 끌어다 놓으세요</strong><p>또는 클릭해서 내 컴퓨터에서 파일을 선택하세요. 올리기 전에 미리보기로 확인해요.</p><button type="button">파일 선택하기</button><small>CSV·엑셀(.xlsx, 첫 시트) · 최대 5MB</small></>}
          </div>
        )}
        <div className="upload-guide">
          <span><Icon name="check" size={15} /> 첫 행은 열 이름 (판매일자·메뉴명·판매수량, 달라도 직접 골라요)</span>
          <span><Icon name="check" size={15} /> 날짜는 YYYY-MM-DD 형식</span>
          <span><Icon name="check" size={15} /> 메뉴명은 메뉴·레시피에 등록된 이름과 같아야 해요</span>
          <span><Icon name="check" size={15} /> 판매수량은 잔(개) 수</span>
        </div>
        {/* 양식 예시. 다운로드 받는 파일이랑 같은 내용 */}
        <div className="csv-example">
          <p>CSV 예시</p>
          <table>
            <thead><tr><th>판매일자</th><th>메뉴명</th><th className="right">판매수량</th></tr></thead>
            <tbody>{salesApi.template().trim().split('\n').slice(1).map((line) => {
              const [date, menu, quantity] = line.split(',');
              return <tr key={menu}><td>{date}</td><td>{menu}</td><td className="right">{quantity}</td></tr>;
            })}</tbody>
          </table>
        </div>
        {uploadError && <p className="form-error"><Icon name="alert" size={16} />{uploadError}</p>}
      </section>

      {result && <UploadResult result={result} onReprocess={lastSent ? reprocess : undefined} onOpenInventory={onOpenInventory} />}

      {/* 업로드 이력 (GET /sales/uploads) */}
      <section className="upload-history-card">
        <div className="history-heading"><div><h2>최근 업로드 이력</h2><p>최근 30일간 업로드한 판매 데이터예요.</p></div></div>
        <AsyncView state={history} isEmpty={(list) => list.length === 0}
          empty={<EmptyState icon="upload" title="아직 올린 판매 데이터가 없어요" description="CSV 양식을 받아 메뉴 판매 데이터를 채운 뒤 위에서 올려주세요." action={<button type="button" onClick={downloadTemplate}>CSV 양식 받기</button>} />}>
          {(list) => (
            <table className="history-table">
              <thead><tr><th>업로드 일시</th><th>파일명</th><th className="right">전체 행</th><th className="right">저장됨</th><th className="right">오류 행</th><th>처리 상태</th></tr></thead>
              <tbody>{list.map((entry) => (
                <tr key={entry.id}>
                  <td>{formatDateTime(entry.uploadedAt)}</td>
                  <td><span className="history-file"><Icon name="items" size={16} />{entry.fileName}</span></td>
                  <td className="right">{entry.total}건</td>
                  <td className="right success-number">{entry.success}건</td>
                  <td className={`right ${entry.failed ? 'failure-number' : ''}`}>{entry.failed}건</td>
                  <td><StatusBadge tone={entry.rejected || entry.failed ? 'warning' : 'success'}>{entry.rejected || entry.failed ? '업로드 실패' : '완료'}</StatusBadge></td>
                </tr>
              ))}</tbody>
            </table>
          )}
        </AsyncView>
      </section>
    </div>
  );
}
