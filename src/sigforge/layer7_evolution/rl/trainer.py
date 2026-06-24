from __future__ import annotations

from pathlib import Path

from sigforge.layer7_evolution.rl.env import ForecastPositionEnv, load_forecast_position_records


class GPUPositionSizingTrainer:
    """Train a PPO position-sizing policy on forecast history (GPU when available)."""

    def __init__(self, *, timesteps: int = 10_000, device: str = "auto") -> None:
        self._timesteps = timesteps
        self._device = device

    async def train(self, dataset_path: str, *, model_dir: str | Path = "data/rl_models") -> dict:
        records = load_forecast_position_records(dataset_path)
        if len(records) < 40:
            return {
                "status": "insufficient_data",
                "dataset": dataset_path,
                "samples": len(records),
                "policy": None,
            }

        try:
            import gymnasium as gym
            import torch
            from stable_baselines3 import PPO
        except ImportError:
            return await self._train_numpy_fallback(records, dataset_path)

        device = self._resolve_device(torch, self._device)
        env = ForecastPositionEnv(records)
        vec_env = _GymnasiumAdapter(env)
        model_dir = Path(model_dir)
        model_dir.mkdir(parents=True, exist_ok=True)
        policy_path = model_dir / "position_ppo.zip"

        model = PPO(
            "MlpPolicy",
            vec_env,
            verbose=0,
            device=device,
            n_steps=min(256, len(records)),
            batch_size=64,
        )
        model.learn(total_timesteps=min(self._timesteps, len(records) * 20))
        model.save(str(policy_path))

        eval_reward = _evaluate_policy(model, vec_env)
        return {
            "status": "trained",
            "dataset": dataset_path,
            "policy": "ppo_mlp",
            "policy_path": str(policy_path),
            "device": device,
            "samples": len(records),
            "eval_reward": eval_reward,
            "size_buckets": list(ForecastPositionEnv.SIZE_BUCKETS),
        }

    async def _train_numpy_fallback(self, records: list[tuple[float, float]], dataset_path: str) -> dict:
        correct = 0
        high_pairs: list[tuple[float, int]] = []
        for prob, actual_ret in records:
            signed = actual_ret if prob >= 0.5 else -actual_ret
            hit = signed > 0
            correct += int(hit)
            if prob >= 0.6 or prob <= 0.4:
                high_pairs.append((prob, int(hit)))
        overall = correct / len(records)
        high_acc = (
            sum(h for _, h in high_pairs) / len(high_pairs) if high_pairs else overall
        )
        size_pct = 0.10
        if high_acc >= 0.58:
            size_pct = 0.20
        elif high_acc >= 0.54:
            size_pct = 0.15
        elif high_acc < 0.50:
            size_pct = 0.05
        return {
            "status": "trained_cpu_fallback",
            "dataset": dataset_path,
            "policy": "kelly_fraction_v1",
            "recommended_size_pct_equity": size_pct,
            "overall_accuracy": overall,
            "high_conf_accuracy": high_acc,
            "samples": len(records),
            "device": "cpu",
        }

    def _resolve_device(self, torch, pref: str) -> str:
        if pref == "auto":
            return "cuda" if torch.cuda.is_available() else "cpu"
        return pref


class _GymnasiumAdapter:
    """Minimal VecEnv-like wrapper for SB3."""

    def __init__(self, env: ForecastPositionEnv) -> None:
        self.env = env
        self.observation_space = env.observation_space
        self.action_space = env.action_space

    def reset(self):
        obs, _info = self.env.reset()
        return obs

    def step(self, action):
        obs, reward, terminated, truncated, info = self.env.step(int(action))
        done = terminated or truncated
        return obs, reward, done, info


def _evaluate_policy(model, env: _GymnasiumAdapter) -> float:
    obs = env.reset()
    total = 0.0
    done = False
    while not done:
        action, _ = model.predict(obs, deterministic=True)
        obs, reward, done, _ = env.step(action)
        total += float(reward)
    return total
