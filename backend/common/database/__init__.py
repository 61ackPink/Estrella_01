"""跨业务数据库异常识别能力。"""

from common.database.integrity import is_unique_constraint_violation


__all__ = ["is_unique_constraint_violation"]
