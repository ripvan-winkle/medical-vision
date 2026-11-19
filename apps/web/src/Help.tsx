import { useEffect, useState } from "react";
import { RouteButton } from "./RouteButton";
import { request, type IdentityFailure } from "./identity";
import { Alert, PageFrame, PageHeader, SurfaceCard } from "./ui-contract/components";

const GUIDE_SAMPLE = "sample-1";

type SampleGuide = {
  available: boolean;
  label: string;
  record: { id: string; run_id: string | null; status: string | null; revision_id: string | null } | null;
};

export function Help({ onIdentityFailure }: { onIdentityFailure: IdentityFailure }) {
  const [guide, setGuide] = useState<SampleGuide | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    void request<SampleGuide>(`/api/samples/${GUIDE_SAMPLE}/guide`, { signal: controller.signal })
      .then((value) => {
        if (!controller.signal.aborted) setGuide(value);
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        if (error instanceof Error && error.message === "401") onIdentityFailure("401");
        else setFailed(true);
      });
    return () => controller.abort();
  }, [onIdentityFailure]);
  const record = guide?.record;
  const runPath = record?.run_id ? `/runs/${record.run_id}` : null;
  const historyPath = runPath ? `${runPath}/history` : null;
  const revisionPath = historyPath && record?.revision_id ? `${historyPath}/${record.revision_id}` : null;
  return (
    <PageFrame kind="workspace">
      <PageHeader
        title="使用指南"
        description="了解影像研究、人工复核和已保存版本。仅供研究与学习，不构成诊断、治疗或临床决策。"
        actions={
          <>
            <RouteButton to="/">返回影像工作台</RouteButton>
            <RouteButton to="/records">查看影像记录</RouteButton>
          </>
        }
      />
      <SurfaceCard title={`样例练习 · ${guide?.label ?? "样例 1"}`}>
        {failed && <Alert type="warning" showIcon title="暂时无法读取样例状态，可从工作台或影像记录继续。" />}
        {!guide && !failed && <p role="status">正在查找该样例的可用状态和本人记录…</p>}
        <section aria-labelledby="help-run">
          <h2 id="help-run">选择影像与启动研究</h2>
          <p>在工作台选择此样例，确认预览的影像和来源，点击「开始分析」创建本人记录并启动运行。选择图片不会运行模型。</p>
          {guide && !guide.available && <p>当前环境未启用此样例，可继续查看本人已保存的结果。</p>}
          {guide?.available && <RouteButton to={`/?sample=${GUIDE_SAMPLE}`}>定位此样例</RouteButton>}
        </section>
        <section aria-labelledby="help-review">
          <h2 id="help-review">打开结果与恢复进度</h2>
          <p>运行成功后可查看模型结果并开始复核。若运行失败或中断，可在运行页点击「重试未完成阶段」。若启动状态未知，先点击「重新查询运行状态」。</p>
          <p>研究结果就绪后可编辑解释、意见和备注。「同步草稿」保存编辑进度，「保存版本」生成正式版本。未同步内容在刷新或关闭页面后可能丢失。若保存结果未知，请先点击「查询原保存结果」。</p>
          {runPath ? (
            <>
              <p>此入口打开你最近更新的该样例记录所对应的最新运行。</p>
              <RouteButton to={runPath}>{record?.status === "succeeded" ? "查看样例结果" : "查看样例运行与恢复入口"}</RouteButton>
            </>
          ) : record ? (
            <RouteButton to={`/records/${record.id}`}>打开本人样例记录</RouteButton>
          ) : guide && <p>尚无该样例的本人未归档记录。归档记录可在影像记录内查看。</p>}
        </section>
        <section aria-labelledby="help-history">
          <h2 id="help-history">从记录回看历史</h2>
          <p>
            首次保存正式版本后，可进入历史查看版本和 Check。此前可从「影像记录」打开本人记录。历史版本只读，切换前按页面提示处理当前草稿。
          </p>
          {historyPath && <RouteButton to={historyPath}>查看样例正式版本历史</RouteButton>}
        </section>
        <section aria-labelledby="help-scores">
          <h2 id="help-scores">理解模型分数和工程核对</h2>
          <p>
            模型分数未经校准。例如 0.8 不等于 80% 患病概率，也不表示有 80%
            的判断把握；分数不代表病情严重程度，低分不能排除疾病。分数缺失表示没有该值，不等于零。
          </p>
          <p>
            医学评价尚未验证。工程 Check
            用于核对引用、标签、分数一致性，以及文本缺失或数字提示；它不能证明医学正确，人工意见也不是医学真值。请结合原始
            Evidence 和机器原稿自行核对。
          </p>
        </section>
        <section aria-labelledby="help-report">
          <h2 id="help-report">报告与导出</h2>
          <p>
            有正式版本时，点击「选择检查并预览报告」，明确选择一次 Check 后打开预览。选定栏目和摘要条目后，预览与 PDF 同步更新。
          </p>
          <p>
            点击「下载 JSON」获取完整的固定快照和本次展示选择。点击「打印 / 另存
            PDF」打开浏览器打印对话框。取消后可继续查看预览；浏览器打开对话框不代表文件已保存。
          </p>
          {revisionPath && <RouteButton to={`${revisionPath}/report`}>选择样例报告的 Check</RouteButton>}
        </section>
        <section aria-labelledby="help-data">
          <h2 id="help-data">数据去向</h2>
          <p>
            选图与确认在本地处理。后续解释默认不发送图片，只使用必要的结构化证据。外部提供方和发送须另行授权。
          </p>
        </section>
        <section aria-labelledby="help-errors">
          <h2 id="help-errors">遇到问题</h2>
          <p>
            普通读取失败时，请查看页面上的提示，使用对应的重试或重新读取入口。若启动结果未知，先按提示重新查询运行状态。
          </p>
        </section>
      </SurfaceCard>
    </PageFrame>
  );
}
