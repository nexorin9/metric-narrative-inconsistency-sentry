import { execSync } from 'child_process';
import * as fs from 'fs';
import * as path from 'path';
import chalk from 'chalk';
import { formatContradiction, formatEWMA, formatSummary } from '../utils/formatters';
import { Colors } from '../utils/colors';
import { t, Lang } from '../i18n';

// 严重程度评分映射（与Python CLI保持一致）
const SEVERITY_SCORES: Record<number, number> = {
  1: 5,  // ZERO_VS_HISTORY - 最严重
  2: 4,  // DIRECTION_MISMATCH
  3: 4,  // STABLE_VS_CHANGE
  4: 3,  // STABLE_VS_VARIANCE
  5: 2,  // NORMAL_VS_ALERT - 最轻微
};

function getSeverityScore(rule: number): number {
  return SEVERITY_SCORES[rule] ?? 2;
}

interface AnalyzeOptions {
  data: string;
  output: string;
  lambda: string;
  baselineSeasons: string;
  severityThreshold: string;
}

export async function analyze(options: AnalyzeOptions, lang: Lang = 'zh'): Promise<void> {
  const dataDir = path.resolve(options.data);
  const lambda = parseFloat(options.lambda);
  const baselineSeasons = parseInt(options.baselineSeasons, 10);
  const severityThreshold = parseInt(options.severityThreshold, 10);

  // Print header with i18n
  console.log(chalk.blue.bold(`\n=== ${t('cli.title', lang)} ===\n`));
  console.log(chalk.gray(`${t('cli.data_dir', lang)}: ${dataDir}`));
  console.log(chalk.gray(`${t('cli.ewma_lambda', lang)}: ${lambda}`));
  console.log(chalk.gray(`${t('cli.baseline_seasons', lang)}: ${baselineSeasons}`));
  console.log(chalk.gray(`${t('cli.severity_threshold', lang)}: ${severityThreshold}\n`));

  // 定义结果文件路径
  const metricDataPath = path.join(dataDir, 'metric_data.json');
  const narrativeDataPath = path.join(dataDir, 'narrative_data.json');
  const ewmaResultsPath = path.join(dataDir, 'ewma_results.json');
  const contradictionsPath = path.join(dataDir, 'contradictions.json');

  // 检查数据文件
  if (!fs.existsSync(metricDataPath)) {
    console.log(chalk.yellow(`⚠ ${t('cli.metric_data_missing', lang)}`));
    console.log(chalk.gray(`${lang === 'zh' ? '提示: 运行 Python 数据模拟器生成数据' : 'Tip: Run Python data simulator to generate data'}: python -m src.data_simulator\n`));
  }

  if (!fs.existsSync(narrativeDataPath)) {
    console.log(chalk.yellow(`⚠ ${t('cli.narrative_data_missing', lang)}`));
  }

  // 调用Python EWMA引擎
  if (fs.existsSync(metricDataPath)) {
    console.log(chalk.blue(`--- ${t('cli.ewma_control_chart_analysis', lang)} ---\n`));

    const ewmaCmd = `python -m src.ewma_engine --data "${metricDataPath}" --lambda ${lambda} --baseline-seasons ${baselineSeasons} --output "${ewmaResultsPath}"`;
    try {
      execSync(ewmaCmd, { encoding: 'utf-8', stdio: 'pipe' });
      // 读取EWMA结果文件
      if (fs.existsSync(ewmaResultsPath)) {
        const ewmaData = JSON.parse(fs.readFileSync(ewmaResultsPath, 'utf-8'));
        formatEWMA(ewmaData, lang);
      }
    } catch (error: any) {
      console.log(chalk.yellow(`${lang === 'zh' ? 'EWMA分析未生成结果' : 'EWMA analysis did not produce results'}:`), error.message);
    }
  }

  // 调用Python矛盾检测引擎
  if (fs.existsSync(metricDataPath) && fs.existsSync(narrativeDataPath)) {
    console.log(chalk.blue(`--- ${t('cli.contradiction_detection', lang)} ---\n`));

    // 确保ewma_results.json存在（矛盾检测需要它）
    if (!fs.existsSync(ewmaResultsPath)) {
      console.log(chalk.yellow(`⚠ ${lang === 'zh' ? '警告: ewma_results.json 不存在，先运行EWMA分析' : 'Warning: ewma_results.json not found, run EWMA analysis first'}`));
      // 生成ewma_results
      const ewmaCmd = `python -m src.ewma_engine --data "${metricDataPath}" --lambda ${lambda} --baseline-seasons ${baselineSeasons} --output "${ewmaResultsPath}"`;
      try {
        execSync(ewmaCmd, { encoding: 'utf-8', stdio: 'pipe' });
      } catch (error: any) {
        console.log(chalk.yellow(`${lang === 'zh' ? 'EWMA分析失败' : 'EWMA analysis failed'}:`), error.message);
      }
    }

    if (fs.existsSync(ewmaResultsPath)) {
      const contradictionCmd = `python -m src.contradiction_engine --ewma-results "${ewmaResultsPath}" --narrative-data "${narrativeDataPath}" --output "${contradictionsPath}"`;
      try {
        execSync(contradictionCmd, { encoding: 'utf-8', stdio: 'pipe' });

        // 读取矛盾检测结果文件
        if (fs.existsSync(contradictionsPath)) {
          const results = JSON.parse(fs.readFileSync(contradictionsPath, 'utf-8'));
          const contradictions = results.contradictions || [];

          // 为矛盾添加严重程度评分并标准化字段（如果缺失）
          contradictions.forEach((c: any) => {
            if (c.severity_score === undefined) {
              c.severity_score = getSeverityScore(c.rule);
            }
            // 标准化字段名以匹配 formatContradiction 期望
            if (c.contradiction_type === undefined && c.rule !== undefined) {
              c.contradiction_type = `${lang === 'zh' ? '规则' : 'Rule'}${c.rule}: ${c.description}`;
            }
            if (c.text_evidence === undefined && c.narrative_excerpt !== undefined) {
              c.text_evidence = c.narrative_excerpt;
            }
            if (c.numeric_evidence === undefined && c.evidence !== undefined) {
              c.numeric_evidence = c.evidence;
            }
          });

          // 按严重程度过滤
          const filtered = contradictions.filter((c: any) => c.severity_score >= severityThreshold);

          if (filtered.length === 0) {
            console.log(chalk.green(`✓ ${t('cli.no_contradictions', lang)}`));
          } else {
            const foundMsg = t('cli.contradictions_found', lang, { threshold: severityThreshold });
            console.log(chalk.red.bold(`\n⚠ ${foundMsg}\n`));
            filtered.forEach((c: any, index: number) => {
              formatContradiction(c, index + 1, lang);
            });

            // 输出JSON结果
            if (options.output) {
              fs.writeFileSync(options.output, JSON.stringify(filtered, null, 2), 'utf-8');
              console.log(chalk.gray(`\n${lang === 'zh' ? 'JSON结果已保存到' : 'JSON results saved to'}: ${options.output}`));
            }
          }

          formatSummary(filtered, lang);
        }

      } catch (error: any) {
        console.log(chalk.yellow(`${lang === 'zh' ? '矛盾检测未生成结果' : 'Contradiction detection did not produce results'}:`), error.message);
      }
    }
  }

  console.log();
}
