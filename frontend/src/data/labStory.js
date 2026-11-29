/** 决策现场两屏引导：看清再拍板 → 程序讲解。第一屏不要剧透最优。
 * 口播语气见 docs/决策现场-口播语气.md：老师对学生说话，少用验算/揭晓/记下拍板。
 */

export function storyPlay({
  setting,
  speak,
  meanings,
  tableCaption,
  lead,
  guessNote,
  questions,
  explain,
  flip,
  lockPayoffs = false,
  showParams = false,
  answer,
  choices,
  metricLabel,
  unit,
  table,
}) {
  return {
    story: true,
    guessFirst: true,
    lockPayoffs: !!lockPayoffs,
    showParams: !!showParams,
    ...(answer ? { answer } : {}),
    ...(choices ? { choices } : {}),
    ...(metricLabel ? { metricLabel } : {}),
    ...(unit ? { unit } : {}),
    ...(table ? { table } : {}),
    ...(guessNote ? { guessNote } : {}),
    scene: {
      setting,
      speak,
      meanings,
      tableCaption,
      lead,
      guessNote,
    },
    questions,
    explain,
    ...(flip ? { flip } : {}),
  };
}
