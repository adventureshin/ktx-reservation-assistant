"""Command-line Korail reservation runner without Telegram."""
import argparse
import getpass
import os
import sys
import time
from dataclasses import dataclass
from typing import Any, Optional, Sequence

from config.settings import settings
from utils.validators import InputValidator


class CliError(ValueError):
    """Raised when CLI input is invalid."""


@dataclass
class ReservationConfig:
    """Validated reservation settings for one CLI run."""

    username: str
    password: str
    dep_date: str
    src_locate: str
    dst_locate: str
    dep_time: str
    max_dep_time: str
    train_type: Any
    reserve_option: Any
    passenger_count: int
    seat_strategy: str
    max_attempts: Optional[int]


TRAIN_TYPE_ALIASES = {
    "1": "KTX",
    "KTX": "KTX",
    "TRAIN_TYPE.KTX": "KTX",
    "TRAINTYPE.KTX": "KTX",
    "100": "KTX",
    "2": "ALL",
    "ALL": "ALL",
    "TRAIN_TYPE.ALL": "ALL",
    "TRAINTYPE.ALL": "ALL",
    "0": "ALL",
}

RESERVE_OPTION_ALIASES = {
    "1": "GENERAL_FIRST",
    "GENERAL_FIRST": "GENERAL_FIRST",
    "RESERVEOPTION.GENERAL_FIRST": "GENERAL_FIRST",
    "RESERVE_OPTION.GENERAL_FIRST": "GENERAL_FIRST",
    "2": "GENERAL_ONLY",
    "GENERAL_ONLY": "GENERAL_ONLY",
    "RESERVEOPTION.GENERAL_ONLY": "GENERAL_ONLY",
    "RESERVE_OPTION.GENERAL_ONLY": "GENERAL_ONLY",
    "3": "SPECIAL_FIRST",
    "SPECIAL_FIRST": "SPECIAL_FIRST",
    "RESERVEOPTION.SPECIAL_FIRST": "SPECIAL_FIRST",
    "RESERVE_OPTION.SPECIAL_FIRST": "SPECIAL_FIRST",
    "4": "SPECIAL_ONLY",
    "SPECIAL_ONLY": "SPECIAL_ONLY",
    "RESERVEOPTION.SPECIAL_ONLY": "SPECIAL_ONLY",
    "RESERVE_OPTION.SPECIAL_ONLY": "SPECIAL_ONLY",
}

SEAT_STRATEGY_ALIASES = {
    "1": "consecutive",
    "CONSECUTIVE": "consecutive",
    "TOGETHER": "consecutive",
    "2": "random",
    "RANDOM": "random",
    "SEPARATE": "random",
}


def env_value(*names: str, default: Optional[str] = None) -> Optional[str]:
    """Return the first non-empty environment variable value."""
    for name in names:
        value = os.environ.get(name)
        if value:
            return value
    return default


def normalize_alias(value: str) -> str:
    """Normalize enum-like CLI values for alias lookup."""
    return value.strip().upper().replace(" ", "_").replace("-", "_")


def import_korail2_enums():
    try:
        from korail2 import ReserveOption, TrainType
    except ModuleNotFoundError as exc:
        raise CliError("korail2 패키지가 없습니다. 먼저 make install을 실행해주세요.") from exc
    return TrainType, ReserveOption


def import_korail_service():
    try:
        from services.korail_service import DuplicateReservationError, KorailService
    except ModuleNotFoundError as exc:
        if exc.name == "korail2":
            raise CliError("korail2 패키지가 없습니다. 먼저 make install을 실행해주세요.") from exc
        raise
    return KorailService, DuplicateReservationError


def parse_train_type(value: str) -> Any:
    key = normalize_alias(value)
    if key not in TRAIN_TYPE_ALIASES:
        raise CliError("열차 종류는 KTX 또는 ALL 중 하나로 입력해주세요.")
    TrainType, _ = import_korail2_enums()
    return getattr(TrainType, TRAIN_TYPE_ALIASES[key])


def parse_reserve_option(value: str) -> Any:
    key = normalize_alias(value)
    if key not in RESERVE_OPTION_ALIASES:
        raise CliError(
            "좌석 옵션은 GENERAL_FIRST, GENERAL_ONLY, SPECIAL_FIRST, "
            "SPECIAL_ONLY 중 하나로 입력해주세요."
        )
    _, ReserveOption = import_korail2_enums()
    return getattr(ReserveOption, RESERVE_OPTION_ALIASES[key])


def parse_seat_strategy(value: str) -> str:
    key = normalize_alias(value)
    if key not in SEAT_STRATEGY_ALIASES:
        raise CliError("좌석 배치는 consecutive 또는 random 중 하나로 입력해주세요.")
    return SEAT_STRATEGY_ALIASES[key]


def normalize_time(value: str, *, for_departure: bool, allow_2400: bool = False) -> str:
    """Normalize HHMM, HH:MM, or HHMMSS time input."""
    normalized = value.strip().replace(":", "")

    if allow_2400 and normalized == "2400":
        return normalized

    if len(normalized) == 6 and normalized.isdigit():
        hhmm = normalized[:4]
        seconds = int(normalized[4:])
        if seconds > 59:
            raise CliError("초는 00-59 사이여야 합니다.")
    elif len(normalized) == 4 and normalized.isdigit():
        hhmm = normalized
        normalized = f"{normalized}00"
    else:
        raise CliError("시간은 HHMM 또는 HH:MM 형식으로 입력해주세요. 예: 0900")

    valid, error = InputValidator.validate_time(hhmm)
    if not valid:
        raise CliError(error or "시간 형식이 올바르지 않습니다.")

    return normalized if for_departure else hhmm


def prompt_value(
    label: str,
    value: Optional[str],
    *,
    secret: bool = False,
    default: Optional[str] = None,
    no_prompt: bool = False,
) -> str:
    """Use a provided value or ask the user interactively."""
    if value:
        return value.strip()

    if no_prompt or not sys.stdin.isatty():
        raise CliError(f"{label} 값이 필요합니다.")

    suffix = f" [{default}]" if default else ""
    prompt = f"{label}{suffix}: "
    typed = getpass.getpass(prompt) if secret else input(prompt)
    typed = typed.strip()
    if typed:
        return typed
    if default is not None:
        return default
    raise CliError(f"{label} 값이 필요합니다.")


def validate_with_message(name: str, value: str, validator) -> str:
    try:
        valid, error = validator(value)
    except ModuleNotFoundError as exc:
        raise CliError(f"{exc.name} 패키지가 없습니다. 먼저 make install을 실행해주세요.") from exc
    if not valid:
        raise CliError(f"{name}: {error}")
    return value.strip()


def optional_int(value: Optional[str], name: str) -> Optional[int]:
    if value is None or value == "":
        return None
    try:
        parsed = int(value)
    except ValueError as exc:
        raise CliError(f"{name}은 숫자로 입력해주세요.") from exc
    if parsed < 1:
        raise CliError(f"{name}은 1 이상이어야 합니다.")
    return parsed


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Telegram 없이 Korail 예약만 실행합니다.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "예시:\n"
            "  make run ARGS=\"--dep-date 20260620 --src 서울 --dst 부산 --dep-time 0900\"\n"
            "  KORAIL_DEP_DATE=20260620 KORAIL_SRC=서울 KORAIL_DST=부산 KORAIL_DEP_TIME=0900 make run\n"
        ),
    )
    parser.add_argument("--user", default=env_value("USERID", "KORAIL_USER_ID"))
    parser.add_argument("--password", default=env_value("USERPW", "KORAIL_PASSWORD"))
    parser.add_argument("--dep-date", default=env_value("KORAIL_DEP_DATE"))
    parser.add_argument("--src", default=env_value("KORAIL_SRC", "KORAIL_SRC_LOCATE"))
    parser.add_argument("--dst", default=env_value("KORAIL_DST", "KORAIL_DST_LOCATE"))
    parser.add_argument("--dep-time", default=env_value("KORAIL_DEP_TIME"))
    parser.add_argument("--max-dep-time", default=env_value("KORAIL_MAX_DEP_TIME", default="2400"))
    parser.add_argument("--train-type", default=env_value("KORAIL_TRAIN_TYPE", default="KTX"))
    parser.add_argument(
        "--reserve-option",
        default=env_value("KORAIL_RESERVE_OPTION", default="GENERAL_FIRST"),
    )
    parser.add_argument("--passengers", default=env_value("KORAIL_PASSENGER_COUNT", default="1"))
    parser.add_argument("--seat-strategy", default=env_value("KORAIL_SEAT_STRATEGY", default="consecutive"))
    parser.add_argument("--max-attempts", default=env_value("KORAIL_MAX_ATTEMPTS"))
    parser.add_argument(
        "--no-prompt",
        action="store_true",
        help="필수 값이 없으면 질문하지 않고 바로 오류를 냅니다.",
    )
    return parser


def collect_config(args: argparse.Namespace) -> ReservationConfig:
    username = prompt_value("코레일 ID", args.user, no_prompt=args.no_prompt)
    password = prompt_value("코레일 비밀번호", args.password, secret=True, no_prompt=args.no_prompt)
    dep_date = prompt_value("출발일(YYYYMMDD)", args.dep_date, no_prompt=args.no_prompt)
    src_locate = prompt_value("출발역('역' 제외)", args.src, no_prompt=args.no_prompt)
    dst_locate = prompt_value("도착역('역' 제외)", args.dst, no_prompt=args.no_prompt)
    dep_time = prompt_value("출발시각(HHMM)", args.dep_time, no_prompt=args.no_prompt)

    dep_date = validate_with_message("출발일", dep_date, InputValidator.validate_date)
    src_locate = validate_with_message("출발역", src_locate, InputValidator.validate_station_name)
    dst_locate = validate_with_message("도착역", dst_locate, InputValidator.validate_station_name)
    passenger_count_text = validate_with_message(
        "승객 수",
        str(args.passengers),
        InputValidator.validate_passenger_count,
    )

    if not password:
        raise CliError("코레일 비밀번호 값이 필요합니다.")

    return ReservationConfig(
        username=username,
        password=password,
        dep_date=dep_date,
        src_locate=src_locate,
        dst_locate=dst_locate,
        dep_time=normalize_time(dep_time, for_departure=True),
        max_dep_time=normalize_time(args.max_dep_time, for_departure=False, allow_2400=True),
        train_type=parse_train_type(args.train_type),
        reserve_option=parse_reserve_option(args.reserve_option),
        passenger_count=int(passenger_count_text),
        seat_strategy=parse_seat_strategy(args.seat_strategy),
        max_attempts=optional_int(args.max_attempts, "max-attempts"),
    )


def print_summary(config: ReservationConfig) -> None:
    train_type = getattr(config.train_type, "name", str(config.train_type))
    reserve_option = getattr(config.reserve_option, "name", str(config.reserve_option))
    print()
    print("예약 검색을 시작합니다.")
    print(f"- 구간: {config.src_locate} -> {config.dst_locate}")
    print(f"- 출발일/시각: {config.dep_date} {config.dep_time[:4]}")
    print(f"- 최대 출발시각: {config.max_dep_time}")
    print(f"- 열차 종류: {train_type}")
    print(f"- 좌석 옵션: {reserve_option}")
    print(f"- 승객 수: {config.passenger_count}")
    print(f"- 좌석 배치: {config.seat_strategy}")
    print(
        f"- 조회 간격: 평균 {settings.KORAIL_SEARCH_INTERVAL:g}초 "
        f"(범위 {settings.KORAIL_SEARCH_INTERVAL_MIN:g}-{settings.KORAIL_SEARCH_INTERVAL_MAX:g}초)"
    )
    print()


def describe_reservation(reservation) -> str:
    reservations = getattr(reservation, "_all_reservations", None)
    if not reservations:
        return str(reservation)

    lines = []
    for index, item in enumerate(reservations, 1):
        lines.append(f"좌석 {index}: {item}")
    return "\n".join(lines)


def run_reservation(config: ReservationConfig) -> int:
    KorailService, DuplicateReservationError = import_korail_service()
    korail = KorailService()

    print("코레일 로그인을 시도합니다...")
    if not korail.login(config.username, config.password):
        print("코레일 로그인에 실패했습니다. ID/비밀번호를 확인해주세요.", file=sys.stderr)
        return 1

    print("로그인 성공. 좌석이 나올 때까지 검색합니다. 중단하려면 Ctrl+C를 누르세요.")

    while True:
        try:
            reservation = korail.search_and_reserve_loop(
                dep_date=config.dep_date,
                src_locate=config.src_locate,
                dst_locate=config.dst_locate,
                dep_time=config.dep_time,
                max_dep_time=config.max_dep_time,
                train_type=config.train_type,
                reserve_option=config.reserve_option,
                passenger_count=config.passenger_count,
                seat_strategy=config.seat_strategy,
                max_attempts=config.max_attempts,
            )
            break
        except DuplicateReservationError:
            print("동일한 예약 내역이 감지되었습니다. 10초 후 다시 검색합니다.")
            time.sleep(10)

    if not reservation:
        print("예약하지 못하고 종료되었습니다. 조건이나 max-attempts 설정을 확인해주세요.", file=sys.stderr)
        return 1

    print()
    print("예약에 성공했습니다.")
    print("결제 제한 시간 안에 코레일 사이트에서 결제를 완료해주세요.")
    print(settings.KORAIL_PAYMENT_URL)
    print()
    print(describe_reservation(reservation))
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    settings.STATION_REDIS_CACHE_ENABLED = False
    settings.STATION_API_REFRESH_ENABLED = False

    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        config = collect_config(args)
        print_summary(config)
        return run_reservation(config)
    except KeyboardInterrupt:
        print("\n사용자 요청으로 중단했습니다.")
        return 130
    except CliError as exc:
        parser.error(str(exc))
        return 2


if __name__ == "__main__":
    sys.exit(main())
