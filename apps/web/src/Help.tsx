import { RouteButton } from "./RouteButton";
import { PageFrame, PageHeader, SurfaceCard } from "./ui-contract/components";

export function Help() {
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
      <SurfaceCard>
        <section aria-labelledby="help-run">
          <h2 id="help-run">选择影像与启动研究</h2>
          <p>
            在影像工作台选择样例或上传图片，预览并确认后创建记录。选择图片不会运行模型；进入记录后，需手动点击「启动研究运行」。
          </p>
        </section>
        <section aria-labelledby="help-review">
          <h2 id="help-review">复核、草稿和正式版本</h2>
          <p>
            研究结果就绪后可开始人工复核，编辑解释、选择意见并填写原因和总体备注。「同步草稿」用于之后继续编辑；它不是正式版本。未同步内容在刷新或关闭页面后可能丢失。
          </p>
          <p>
            点击「保存版本」才会明确保存正式版本。若显示保存结果未知，请先点击「查询原保存结果」，保留当前输入并按页面提示处理。
          </p>
        </section>
        <section aria-labelledby="help-history">
          <h2 id="help-history">从记录回看历史</h2>
          <p>
            在「影像记录」打开本人记录，进入对应研究运行，再选择「查看正式版本历史」并打开具体版本。历史版本只读；切换前按页面提示处理当前草稿。
          </p>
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
            在只读历史版本中点击「选择检查并预览报告」，明确选择一次检查并打开报告。预览固定当前版本和所选检查；更改选择后需点击「切换报告预览」才会更新。
          </p>
          <p>
            点击「下载 JSON」获取当前预览的数据；点击「打印 / 另存
            PDF」打开浏览器打印对话框。取消后可继续查看预览；浏览器打开对话框不代表文件已保存。
          </p>
        </section>
        <section aria-labelledby="help-data">
          <h2 id="help-data">数据去向</h2>
          <p>
            选图与确认仅在本地处理和保存；创建记录后须另行启动研究。后续解释默认不发送图片，只使用必要的结构化证据；外部提供方和发送须另行授权。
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
