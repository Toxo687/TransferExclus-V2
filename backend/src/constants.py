from enum import Enum


class Environment(str, Enum):
    DEVELOPMENT = "development"
    TESTING = "testing"
    STAGING = "staging"
    PRODUCTION = "production"

    @property
    def is_debug(self) -> bool:
        return self in (self.DEVELOPMENT, self.TESTING)

    @property
    def is_testing(self) -> bool:
        return self == self.TESTING

    @property
    def is_production(self) -> bool:
        # La pré-production applique exactement les mêmes garde-fous que la production
        return self in (self.STAGING, self.PRODUCTION)
