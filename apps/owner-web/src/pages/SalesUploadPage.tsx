import { useRef, useState } from 'react';
import { salesApi } from '../api';
import type { SalesUploadResult } from '../types';
import { useAsync } from '../hooks/useAsync';
import { formatDateTime } from '../utils/format';
import { Icon } from '../components/Icon';
import { PageHeading } from '../components/PageHeading';
import { StatusBadge } from '../components/StatusBadge';
import { AsyncView, EmptyState } from '../components/StateView';

/** CSV 양식 다운로드. BOM은 엑셀 한글 깨짐 방지용 */
function downloadTemplate() {
  const url = URL.createObjectURL(new Blob([`﻿${salesApi.template()}`], { type: 'text/csv;charset=utf-8' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = 'OrderFit_메뉴판매_양식.csv';
  link.click();
  URL.revokeObjectURL(url);
}

/** 업로드 결과 카드 */
function UploadResult({ result }: { result: SalesUploadResult }) {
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
      {result.rejected && (
        <p className="upload-rejected-note"><Icon name="alert" size={16} />한 줄이라도 틀리면 파일 전체가 저장되지 않아요. 아래 행을 고친 뒤 파일을 다시 올려주세요.</p>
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

/** 판매 데이터 업로드 */
export function SalesUploadPage() {
  const history = useAsync(() => salesApi.history(), []);
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState<string | null>(null); // 올리는 중인 파일 이름
  const [result, setResult] = useState<SalesUploadResult | null>(null);
  const [uploadError, setUploadError] = useState('');

  const processFile = async (file?: File) => {
    if (!file) return;
    setUploading(file.name);
    setResult(null);
    setUploadError('');
    try {
      const uploaded = await salesApi.upload(file);
      setResult(uploaded);
      history.reload();
    } catch (reason) {
      setUploadError(reason instanceof Error ? reason.message : '업로드하지 못했어요.');
    } finally {
      setUploading(null);
      if (inputRef.current) inputRef.current.value = ''; // 같은 파일 다시 올릴 수 있게
    }
  };

  return (
    <div className="content sales-upload-page">
      <PageHeading title="판매 데이터 업로드" description="메뉴별 판매 수량을 올리면 레시피로 재료 사용량을 계산해서 AI가 발주량을 예측해요." />

      <section className="upload-card">
        <div className="upload-card-heading">
          <div><h2>메뉴 판매 CSV 업로드</h2><p>하루 영업이 끝난 뒤 POS에서 받은 메뉴별 판매 수량을 올려주세요.</p></div>
          <button onClick={downloadTemplate}><Icon name="upload" size={17} /> CSV 양식 다운로드</button>
        </div>
        <div
          className={`drop-zone ${dragging ? 'dragging' : ''} ${uploading ? 'uploading' : ''}`}
          onDragOver={(event) => { event.preventDefault(); setDragging(true); }}
          onDragLeave={() => setDragging(false)}
          onDrop={(event) => { event.preventDefault(); setDragging(false); void processFile(event.dataTransfer.files[0]); }}
          onClick={() => !uploading && inputRef.current?.click()}
        >
          <input ref={inputRef} type="file" accept=".csv,text/csv" onChange={(event) => void processFile(event.target.files?.[0])} />
          <div className="drop-icon"><Icon name="upload" size={27} /></div>
          {uploading
            ? <><strong>파일을 확인하고 있어요...</strong><p>{uploading}</p><div className="upload-progress"><i /></div></>
            : <><strong>CSV 파일을 여기에 끌어다 놓으세요</strong><p>또는 클릭해서 내 컴퓨터에서 파일을 선택하세요.</p><button type="button">파일 선택하기</button><small>CSV 형식 · 최대 5MB</small></>}
        </div>
        <div className="upload-guide">
          <span><Icon name="check" size={15} /> 첫 행은 판매일자, 메뉴명, 판매수량</span>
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

      {result && <UploadResult result={result} />}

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
