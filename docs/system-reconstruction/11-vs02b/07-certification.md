# Certification（未到达，诚实记录）

- 无 Candidate → 无 Package（build_evidence_package_from_alpha_evidence 未调用，不伪造 candidate_id）。
- 无 Package → evaluate_certification 未运行（NOT_RUN；不是 NOT_CERTIFIED——区分“跑了判不过”与“没轮到跑”）。
- 若未来 QUALIFIED：package 可直建（gate_passed 取决于真实 stats），certification 将给出真实 CERTIFIED/NOT_CERTIFIED。
