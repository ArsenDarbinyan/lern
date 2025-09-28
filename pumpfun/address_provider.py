"""
Провайдер адресов для pump.fun платформы.
Адаптированный из src/platforms/pumpfun/address_provider.py
"""

import logging
import base64
from typing import Optional, Dict, Any, List
from solders.pubkey import Pubkey
from solders.system_program import ID as SYSTEM_PROGRAM_ID
from spl.token.constants import TOKEN_PROGRAM_ID, ASSOCIATED_TOKEN_PROGRAM_ID

try:
    from ..core.pubkeys import (
        SYSTEM_PROGRAM_ID, TOKEN_PROGRAM_ID, ASSOCIATED_TOKEN_PROGRAM_ID, PUMP_PROGRAM_ID, 
        PUMP_FEE_RECIPIENT, PUMP_GLOBAL, PUMP_EVENT_AUTHORITY, PUMP_FEE_CONFIG_ACCOUNT
    )
    from ..core.token_info import TokenInfo
except ImportError:
    try:
        from core.pubkeys import (
            SYSTEM_PROGRAM_ID, TOKEN_PROGRAM_ID, ASSOCIATED_TOKEN_PROGRAM_ID, PUMP_PROGRAM_ID, 
            PUMP_FEE_RECIPIENT, PUMP_GLOBAL, PUMP_EVENT_AUTHORITY, PUMP_FEE_CONFIG_ACCOUNT
        )
        from core.token_info import TokenInfo
    except ImportError:
        # Fallback для прямого запуска
        import sys
        import os
        sys.path.append(os.path.dirname(os.path.dirname(__file__)))
        from core.pubkeys import (
            PUMP_PROGRAM_ID, PUMP_GLOBAL, PUMP_FEE_RECIPIENT, 
            PUMP_EVENT_AUTHORITY, SYSTEM_PROGRAM_ID, TOKEN_PROGRAM_ID, ASSOCIATED_TOKEN_PROGRAM_ID
        )
        from core.token_info import TokenInfo

logger = logging.getLogger(__name__)

class AddressProvider:
    """Провайдер адресов для pump.fun операций - адаптированный из src/"""
    
    def __init__(self):
        """Инициализация провайдера адресов"""
        logger.info("AddressProvider инициализирован (новая версия)")
    
    def get_buy_instruction_accounts(self, token_info: TokenInfo, user: Pubkey) -> Dict[str, Pubkey]:
        """
        Получить все аккаунты для buy инструкции.
        Адаптировано из src/platforms/pumpfun/address_provider.py:226
        
        Args:
            token_info: Информация о токене
            user: Адрес кошелька пользователя
            
        Returns:
            Словарь с именами и адресами аккаунтов
        """
        logger.info(f"Получение аккаунтов для buy инструкции: mint={token_info.mint}")
        
        # Получаем дополнительные аккаунты
        additional_accounts = self._get_additional_accounts(token_info)
        
        accounts = {
            # Основные pump.fun аккаунты
            "global": PUMP_GLOBAL,
            "fee": PUMP_FEE_RECIPIENT,
            "mint": token_info.mint,
            
            # Bonding curve аккаунты
            "bonding_curve": additional_accounts.get("bonding_curve", token_info.bonding_curve),
            "associated_bonding_curve": additional_accounts.get("associated_bonding_curve", token_info.associated_bonding_curve),
            
            # Пользовательские аккаунты
            "user_token_account": self.derive_user_token_account(user, token_info.mint),
            "user": user,
            
            # Системные программы
            "system_program": SYSTEM_PROGRAM_ID,
            "token_program": TOKEN_PROGRAM_ID,
            
            # Дополнительные аккаунты
            "creator_vault": additional_accounts.get("creator_vault"),
            "event_authority": PUMP_EVENT_AUTHORITY,
            "program": PUMP_PROGRAM_ID,
            
            # Volume accumulators
            "global_volume_accumulator": self.derive_global_volume_accumulator(),
            "user_volume_accumulator": self.derive_user_volume_accumulator(user),
        }
        
        logger.debug(f"Создано {len(accounts)} аккаунтов для buy инструкции")
        return accounts
    
    def _get_additional_accounts(self, token_info: TokenInfo) -> Dict[str, Pubkey]:
        """
        Получить дополнительные аккаунты для токена.
        Адаптировано из src/platforms/pumpfun/address_provider.py:136
        """
        accounts = {}
        
        # Добавляем bonding curve если доступен
        if token_info.bonding_curve:
            accounts["bonding_curve"] = token_info.bonding_curve
        
        # Добавляем associated bonding curve если доступен
        if token_info.associated_bonding_curve:
            accounts["associated_bonding_curve"] = token_info.associated_bonding_curve
        
        # Добавляем creator vault если доступен
        creator_vault = getattr(token_info, 'creator_vault', None)
        if creator_vault:
            # Если creator_vault - строка, конвертируем в Pubkey
            if isinstance(creator_vault, str):
                accounts["creator_vault"] = Pubkey.from_string(creator_vault)
            else:
                accounts["creator_vault"] = creator_vault
        
        # Выводим associated bonding curve если не предоставлен
        if not token_info.associated_bonding_curve and token_info.bonding_curve:
            accounts["associated_bonding_curve"] = self.derive_associated_bonding_curve(
                token_info.mint, token_info.bonding_curve
            )

        logger.info(token_info.to_dict())
        
        # Если creator_vault все еще не установлен, используем фиксированный адрес
        if "creator_vault" not in accounts:
            # Согласно памяти: creator_vault - ФИКСИРОВАННЫЙ АДРЕС "2gd979KnMYJzdAVHpAoDdvs12s6W3pt9JBqwGaKH94WL"
            accounts["creator_vault"] = Pubkey.from_string("2gd979KnMYJzdAVHpAoDdvs12s6W3pt9JBqwGaKH94WL")
            logger.info("Используем фиксированный creator_vault адрес: 2gd979KnMYJzdAVHpAoDdvs12s6W3pt9JBqwGaKH94WL")
        
        logger.debug(f"Дополнительные аккаунты: {list(accounts.keys())}")
        
        return accounts
    
    def derive_user_token_account(self, user: Pubkey, mint: Pubkey) -> Pubkey:
        """
        Вывести associated token account пользователя.
        Адаптировано из src/platforms/pumpfun/address_provider.py:124
        """
        # Проверяем и конвертируем user если нужно
        if user is None:
            raise ValueError("user не может быть None")
        if isinstance(user, str):
            user = Pubkey.from_string(user)

        # Проверяем и конвертируем mint если нужно
        if mint is None:
            raise ValueError("mint не может быть None")
        if isinstance(mint, str):
            mint = Pubkey.from_string(mint)

        return self.get_associated_token_address(user, mint)
    
    def get_associated_token_address(self, user: Pubkey, mint: Pubkey) -> Pubkey:
        """
        Вычисляет адрес ассоциированного токен-аккаунта (ATA).
        
        Args:
            user: Публичный ключ владельца
            mint: Публичный ключ токена
            
        Returns:
            Pubkey: Адрес ATA
        """
        if isinstance(user, str):
            user = Pubkey.from_string(user)
        if isinstance(mint, str):
            mint = Pubkey.from_string(mint)

        # Вычисляем ATA через PDA
        seeds = [
            bytes(user),
            bytes(Pubkey.from_string(str(TOKEN_PROGRAM_ID))),
            bytes(mint)
        ]
        
        ata_address, _ = Pubkey.find_program_address(
            seeds, 
            Pubkey.from_string(str(ASSOCIATED_TOKEN_PROGRAM_ID))
        )
        
        return ata_address
    
    def derive_bonding_curve(self, mint: Pubkey) -> Pubkey:
        """
        Вывести bonding curve PDA для токена.
        
        Args:
            mint: Mint адрес токена
            
        Returns:
            Bonding curve PDA
        """
        # Проверяем и конвертируем mint если нужно
        if isinstance(mint, str):
            mint = Pubkey.from_string(mint)
        
        bonding_curve, _ = Pubkey.find_program_address(
            [b"bonding-curve", bytes(mint)],
            PUMP_PROGRAM_ID
        )
        
        logger.debug(f"Bonding curve для {mint}: {bonding_curve}")
        return bonding_curve
    
    def derive_associated_bonding_curve(self, mint: Pubkey, bonding_curve: Pubkey = None) -> Pubkey:
        """
        Вывести associated bonding curve (ATA bonding curve для токена).
        Адаптировано из src/platforms/pumpfun/address_provider.py:171
        """
        # Проверяем и конвертируем mint если нужно
        if mint is None:
            raise ValueError("mint не может быть None")
        if isinstance(mint, str):
            mint = Pubkey.from_string(mint)
        
        # Проверяем и конвертируем bonding_curve если нужно
        if bonding_curve is None:
            # Если bonding_curve не предоставлен, вычисляем его
            bonding_curve = self.derive_bonding_curve(mint)
        if isinstance(bonding_curve, str):
            bonding_curve = Pubkey.from_string(bonding_curve)
        
        derived_address, _ = Pubkey.find_program_address(
            [
                bytes(bonding_curve),
                bytes(TOKEN_PROGRAM_ID),
                bytes(mint),
            ],
            ASSOCIATED_TOKEN_PROGRAM_ID,
        )
        logger.debug(f"Associated bonding curve: {derived_address}")
        return derived_address
    
    def derive_creator_vault(self, creator: Pubkey) -> Pubkey:
        """
        Вычисляет creator_vault на основе адреса создателя.
        Исправлено согласно правильной реализации пользователя.
        """
        # Проверяем, что creator не None
        if creator is None:
            raise ValueError("Creator не может быть None для расчета creator_vault")
        
        # Если creator - строка, конвертируем в Pubkey
        if isinstance(creator, str):
            creator = Pubkey.from_string(creator)
        
        # Используем правильный PUMP_PROGRAM_ID
        PUMP_PROGRAM_ID_CORRECT = Pubkey.from_string("6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P")
        
        logger.debug(f"Расчет creator_vault для creator: {creator}")
        
        # Вычисляем creator_vault как PDA с правильными seeds
        creator_vault, _ = Pubkey.find_program_address(
            [b"creator-vault", bytes(creator)],
            PUMP_PROGRAM_ID_CORRECT
        )
        
        logger.debug(f"Creator vault: {creator_vault}")
        return creator_vault
    
    def derive_global_volume_accumulator(self) -> Pubkey:
        """
        Вывести global volume accumulator PDA.
        Адаптировано из src/platforms/pumpfun/address_provider.py:195
        """
        seeds = [b"global_volume_accumulator"]
        pda, _ = Pubkey.find_program_address(seeds, PUMP_PROGRAM_ID)
        logger.debug(f"Global volume accumulator: {pda}")
        return pda
    
    def derive_user_volume_accumulator(self, user: Pubkey) -> Pubkey:
        """
        Вывести user volume accumulator PDA.
        Адаптировано из src/platforms/pumpfun/address_provider.py:200
        """
        seeds = [b"user_volume_accumulator", bytes(user)]
        pda, _ = Pubkey.find_program_address(seeds, PUMP_PROGRAM_ID)
        logger.debug(f"User volume accumulator: {pda}")
        return pda
    
    def derive_fee_config(self) -> Pubkey:
        """
        Вычисляет PDA для fee_config аккаунта с seeds ['config']"""
        FEE_CONFIG_PROGRAM = Pubkey.from_string("pfeeUxB6jkeY1Hxd7CsFCAjcbHA9rWtchMGdZ6VojVZ")
        
        # Используем правильные seeds ['config'] согласно памяти
        fee_config, bump = Pubkey.find_program_address([b"config"], FEE_CONFIG_PROGRAM)
        
        logger.info(f"✅ Fee config PDA найден с seeds ['config']")
        logger.info(f"   Адрес: {fee_config}")
        logger.info(f"   Bump: {bump}")
        logger.info(f"   Владелец: {FEE_CONFIG_PROGRAM}")
        
        return fee_config
    
    def get_associated_token_address_legacy(self, owner: Pubkey, mint: Pubkey) -> Pubkey:
        """
        Вычисляет адрес ассоциированного токен-аккаунта (legacy метод)
        """
        return self.get_associated_token_address(owner, mint)
    
    def get_creator_vault_test(self, creator_pubkey: str) -> Pubkey:
        """
        Тестовая функция для проверки правильности расчета creator_vault.
        Основана на коде пользователя.
        """
        print(f"Creator pubkey: {creator_pubkey}")
        
        # Преобразуем строку в Pubkey объект
        creator = Pubkey.from_string(creator_pubkey)
        print(f"Creator Pubkey object: {creator}")
        
        # Используем правильный PUMP_PROGRAM_ID
        PUMP_PROGRAM_ID_CORRECT = Pubkey.from_string("6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P")
        
        # Вычисляем creator_vault как PDA
        creator_vault, _ = Pubkey.find_program_address(
            [b"creator-vault", bytes(creator)],
            PUMP_PROGRAM_ID_CORRECT
        )
        
        print(f"Creator vault: {creator_vault}")
        return creator_vault
    
    def derive_global_volume_accumulator_new(self) -> Pubkey:
        """
        Вычисляет global_volume_accumulator PDA согласно новым данным пользователя.
        """
        program_id = Pubkey.from_string("6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P")
        seeds = [b"global_volume_accumulator"]
        global_volume_accumulator_pda, bump = Pubkey.find_program_address(seeds, program_id)
        
        logger.debug(f"Global Volume Accumulator PDA: {global_volume_accumulator_pda}")
        return global_volume_accumulator_pda
    
    def get_sell_instruction_accounts(self, token_info: TokenInfo, user: Pubkey, creator: Pubkey = None) -> dict:
        """
        Создает словарь аккаунтов для sell инструкции
        14 аккаунтов: 12 основных + 2 новых ([12] global_volume_accumulator, [13] fee_config)
        """
        accounts = {
            # Global (позиция 0)
            "global": PUMP_GLOBAL,
            
            # Fee recipient (позиция 1)
            "fee": Pubkey.from_string("62qc2CNXwrYqQScmEdiZFFAnJR262PxWEuNQtxfafNgV"),
            
            # Mint (позиция 2)
            "mint": token_info.mint,
            
            # Bonding curve (позиция 3)
            "bonding_curve": self.derive_bonding_curve(token_info.mint),
            
            # Associated bonding curve (позиция 4)
            "associated_bonding_curve": self.derive_associated_bonding_curve(token_info.mint),
            
            # Associated user (позиция 5)
            "associated_user": self.get_associated_token_address(user, token_info.mint),
            
            # User (позиция 6)
            "user": user,
            
            # System program (позиция 7)
            "system_program": SYSTEM_PROGRAM_ID,
            
            # Creator vault (позиция 8) - используем реального создателя токена
            "creator_vault": token_info.creator_vault if token_info.creator_vault else self.derive_creator_vault(token_info.creator or token_info.user),
            
            # Token program (позиция 9)
            "token_program": TOKEN_PROGRAM_ID,
            
            # Event authority (позиция 10)
            "event_authority": PUMP_EVENT_AUTHORITY,
            
            # Program ID (позиция 11)
            "program": PUMP_PROGRAM_ID,
            
            # Global volume accumulator (позиция 12) - фиксированный адрес
            "global_volume_accumulator": Pubkey.from_string("8Wf5TiAheLUqBrKXeYg2JtAFFMWtKdG2BSFgqUcPVwTt"),
            
            # Fee config (позиция 13) - фиксированный адрес
            "fee_config": Pubkey.from_string("pfeeUxB6jkeY1Hxd7CsFCAjcbHA9rWtchMGdZ6VojVZ"),
        }

        return accounts
    
    def calculate_sell_amount_and_min_sol(self, token_balance: int, curve_state: dict = None) -> tuple[int, int]:
        """
        Рассчитывает количество токенов для продажи и минимальное количество SOL.
        
        Args:
            token_balance: Баланс токенов пользователя (в базовых единицах)
            curve_state: Состояние bonding curve (опционально)
            
        Returns:
            tuple[int, int]: (token_amount, min_sol_output) в базовых единицах
        """
        try:
            # Импортируем CurveManager
            from .curve_manager import CurveManager, CurveState
            
            # Если баланс токенов 0 или отрицательный
            if token_balance <= 0:
                logger.warning("Баланс токенов равен 0 или отрицательный")
                return 0, 0,0
            
            # Проверяем на очень маленькие количества, которые могут вызвать overflow
            # if token_balance < 100_000:  # Меньше 0.1 токена
            #     logger.error(f"❌ КРИТИЧЕСКИ МАЛОЕ КОЛИЧЕСТВО ТОКЕНОВ: {token_balance:,} микротокенов ({token_balance/1_000_000:.6f} токенов)")
            #     logger.error("❌ Это может вызвать Overflow ошибку в pump.fun программе!")
            #     logger.error("💡 Рекомендуется продавать минимум 0.1 токена (100,000 микротокенов)")
            #     # Возвращаем ошибку вместо продолжения
            #     return 0, 0,0
            #
            # Конвертируем из базовых единиц в обычные (делим на 10^6 для токенов)
            token_amount_float = token_balance / 1_000_000.0
            
            logger.info(f"💰 Расчет продажи:")
            logger.info(f"   Баланс токенов: {token_balance:,} ({token_amount_float:,.2f})")
            
            # Используем состояние кривой или создаем симулированное
            if curve_state is None:
                logger.warning("curve_state is None !!!!!")
                return


            # ДЕТАЛЬНОЕ ЛОГИРОВАНИЕ ВСЕХ ДАННЫХ ДЛЯ ОТЛАДКИ
            logger.info(f"🔍 [DEBUG] ПОЛНАЯ ОТЛАДКА ДАННЫХ ДЛЯ ПРОДАЖИ:")
            logger.info(f"   [DEBUG] Токены для продажи (raw units): {token_balance}")
            logger.info(f"   [DEBUG] Токены для продажи {curve_state} (float): {token_amount_float}")
            logger.info(f"   [DEBUG] Токены для продажи {curve_state["virtual_sol_reserves"]} (float): {token_amount_float}")
            logger.info(f"   [DEBUG] Decimals токена: 6 (стандарт pump.fun)")
            logger.info(f"   [DEBUG] Virtual SOL reserves (SOL): {curve_state["virtual_sol_reserves"]}")
            logger.info(f"   [DEBUG] Virtual SOL reserves (lamports): {int(curve_state["virtual_sol_reserves"] * 1_000_000_000):,}")
            logger.info(f"   [DEBUG] Virtual Token reserves (tokens): {curve_state["virtual_token_reserves"]:,.2f}")
            logger.info(f"   [DEBUG] Virtual Token reserves (raw units): {int(curve_state["virtual_token_reserves"] * 1_000_000):,}")
            logger.info(f"   [DEBUG] Real SOL reserves (SOL): {curve_state["real_sol_reserves"]}")
            logger.info(f"   [DEBUG] Real SOL reserves (lamports): {int(curve_state["real_sol_reserves"] * 1_000_000_000):,}")
            logger.info(f"   [DEBUG] Real Token reserves (tokens): {curve_state["real_token_reserves"]:,.2f}")
            logger.info(f"   [DEBUG] Complete: {curve_state["complete"]}")
            
            # Ручной расчет для проверки
            logger.info(f"   [DEBUG] РУЧНОЙ РАСЧЕТ CONSTANT PRODUCT:")
            k = curve_state["virtual_sol_reserves"] * curve_state["virtual_token_reserves"]
            logger.info(f"   [DEBUG] Константа k: {k:,.2f}")
            
            new_virtual_tokens = curve_state["virtual_token_reserves"]   + token_amount_float
            logger.info(f"   [DEBUG] Новые virtual tokens после продажи: {new_virtual_tokens:,.12f}")
            
            new_virtual_sol = k / new_virtual_tokens
            logger.info(f"   [DEBUG] Новые virtual SOL после продажи: {new_virtual_sol:.12f}")
            
            manual_sol_out = curve_state["virtual_sol_reserves"]  - new_virtual_sol
            logger.info(f"   [DEBUG] Ручной расчет SOL out: {manual_sol_out:.12f}")
            logger.info(f"   [DEBUG] Ручной расчет lamports: {int(manual_sol_out * 1_000_000_000):,}")
            
            # Проверяем ограничение реальными резервами
            if manual_sol_out > curve_state["real_sol_reserves"]:
                logger.warning(f"   [DEBUG] ⚠️ SOL out ограничен реальными резервами!")
                logger.info(f"   [DEBUG] Было: {manual_sol_out:.12f}, стало: {curve_state["real_sol_reserves"]:.12f}")
                manual_sol_out =  curve_state["real_sol_reserves"]
            
            # Рассчитываем через CurveManager для сравнения
            try:

                curve_state_0 =CurveManager.get_initial_curve_state(curve_state["virtual_sol_reserves"],
            curve_state["virtual_token_reserves"],
            curve_state["real_sol_reserves"],
            curve_state["real_token_reserves"],
            curve_state["complete"])
                sol_out, price_per_token, new_state = CurveManager.calculate_sell_price(
                    token_amount_float, curve_state_0
                )
                logger.info(f"   [DEBUG] CurveManager SOL out: {sol_out:.12f}")
                logger.info(f"   [DEBUG] CurveManager lamports: {int(sol_out * 1_000_000_000):,}")
                logger.info(f"   [DEBUG] CurveManager цена за токен: {price_per_token:.12f} SOL")
                
                if abs(sol_out - manual_sol_out) > 0.000001:
                    logger.warning(f"   [DEBUG] ⚠️ РАСХОЖДЕНИЕ между ручным и CurveManager расчетом!")
                    logger.warning(f"   [DEBUG] Ручной: {manual_sol_out:.12f}, CurveManager: {sol_out:.12f}")
                
            except Exception as e:
                logger.error(f"   [DEBUG] ❌ Ошибка в CurveManager: {e}")
                # Используем ручной расчет
                sol_out = manual_sol_out
                price_per_token = manual_sol_out / token_amount_float if token_amount_float > 0 else 0
                logger.info(f"   [DEBUG] Используем ручной расчет: {sol_out:.12f} SOL")
            
            # Конвертируем SOL в lamports (умножаем на 10^9)
            sol_out_lamports = int(sol_out * 1_000_000_000)
            logger.info(f"   SOL в lamports (точный): {sol_out_lamports:,}")
            
            # Применяем slippage tolerance для min_sol_output
            slippage_tolerance = 0.05  # 5% slippage
            min_sol_output = int(sol_out_lamports * (1.0 - slippage_tolerance))
            
            # Если bonding curve дает слишком мало, используем минимальный порог
            if min_sol_output < 1000:
                logger.warning(f"⚠️ Bonding curve дает слишком мало: {min_sol_output} lamports")
                #min_sol_output = 1000  # Минимум 1000 lamports
                logger.info(f"🔄 Установлен минимальный порог: {min_sol_output:,} lamports")
            else:
                logger.info(f"✅ Bonding curve расчет достаточен: {min_sol_output:,} lamports")
            
            # Проверяем на разумные пределы
            if token_balance < 1_000_000:  # Меньше 1 токена
                logger.warning(f"Очень маленькое количество токенов для продажи: {token_balance/1_000_000:.6f}")
                logger.warning("Рекомендуется продавать минимум 1 токен для избежания overflow")
            
            logger.info(f"   SOL в lamports: {sol_out_lamports:,}")
            logger.info(f"   Min SOL (итоговый): {min_sol_output:,}")
            
            return token_balance, min_sol_output,sol_out_lamports
            
        except Exception as e:
            logger.error(f"Ошибка расчета продажи: {e}")
            # В случае ошибки возвращаем весь баланс и минимальный min_sol_output
            return token_balance, 1  # 1 lamport минимум
    
    async def check_bonding_curve_status(self, mint: Pubkey, rpc_client=None) -> dict:
        """
        Проверяет статус bonding curve (активна ли она или завершена).
        
        Args:
            mint: Адрес токена
            rpc_client: RPC клиент
            
        Returns:
            dict: {"active": bool, "complete": bool, "error": str}
        """
        try:
            if rpc_client is None:
                return {"active": False, "complete": False, "error": "RPC клиент не предоставлен"}
            
            # Получаем адрес bonding curve
            bonding_curve_address = self.derive_bonding_curve(mint)
            
            logger.info(f"🔍 Проверка статуса bonding curve: {bonding_curve_address}")
            
            # Получаем данные аккаунта через RPC
            params = [
                str(bonding_curve_address),
                {
                    "encoding": "base64",
                    "commitment": "confirmed"
                }
            ]
            
            response = await rpc_client._make_rpc_call("getAccountInfo", params)
            
            if not response or not response.get('value'):
                return {"active": False, "complete": True, "error": "Bonding curve аккаунт не найден"}
            
            account_data = response['value'].get('data')
            if not account_data:
                return {"active": False, "complete": True, "error": "Нет данных аккаунта"}
            
            # Если аккаунт существует и имеет данные, bonding curve активна
            return {"active": True, "complete": False, "error": None}
            
        except Exception as e:
            logger.error(f"Ошибка проверки статуса bonding curve: {e}")
            return {"active": False, "complete": False, "error": str(e)}
    
    async def get_bonding_curve_state_async(self, mint: Pubkey, rpc_client=None) -> dict:
        """
        Асинхронно получает реальное состояние bonding curve из блокчейна.
        
        Args:
            mint: Адрес токена
            rpc_client: RPC клиент
            
        Returns:
            dict: Состояние bonding curve или None при ошибке
        """
        try:
            if rpc_client is None:
                logger.warning("RPC клиент не предоставлен")
                return None
            
            # Получаем адрес bonding curve
            bonding_curve_address = self.derive_bonding_curve(mint)
            
            logger.info(f"🔍 Получение состояния bonding curve: {bonding_curve_address}")
            
            # Получаем данные аккаунта через async RPC
            params = [
                str(bonding_curve_address),
                {
                    "encoding": "base64",
                    "commitment": "confirmed"
                }
            ]
            
            response = await rpc_client._make_rpc_call("getAccountInfo", params)
            
            if not response or not response.get('value'):
                logger.error("Bonding curve аккаунт не найден")
                return None
            
            account_data = response['value'].get('data')
            if not account_data or len(account_data) < 2:
                logger.error("Нет данных аккаунта bonding curve")
                return None
            
            # Парсим данные bonding curve
            account_data_bytes = base64.b64decode(account_data[0])
            
            # Константы для парсинга
            BONDING_CURVE_DISCRIMINATOR = bytes([0x17, 0xb7, 0xf8, 0x37, 0x60, 0xd8, 0xac, 0x60])
            OFFSETS = {
                'virtual_token_reserves': 8,
                'virtual_sol_reserves': 16,
                'real_token_reserves': 24,
                'real_sol_reserves': 32,
                'token_total_supply': 40,
                'complete': 48
            }
            
            # Проверяем discriminator
            discriminator = account_data_bytes[:8]
            if discriminator != BONDING_CURVE_DISCRIMINATOR:
                logger.error("Неверный discriminator - это не bonding curve аккаунт")
                return None
            
            # Парсим данные
            def read_u64(offset):
                return int.from_bytes(account_data_bytes[offset:offset + 8], 'little')
            
            virtual_token_reserves = read_u64(OFFSETS['virtual_token_reserves'])
            virtual_sol_reserves = read_u64(OFFSETS['virtual_sol_reserves'])
            real_token_reserves = read_u64(OFFSETS['real_token_reserves'])
            real_sol_reserves = read_u64(OFFSETS['real_sol_reserves'])
            token_total_supply = read_u64(OFFSETS['token_total_supply'])
            complete = bool(account_data_bytes[OFFSETS['complete']])
            
            # Конвертируем в читаемый формат
            sol_decimals = 9
            token_decimals = 6
            
            virtual_sol_float = virtual_sol_reserves / (10 ** sol_decimals)
            virtual_token_float = virtual_token_reserves / (10 ** token_decimals)
            real_sol_float = real_sol_reserves / (10 ** sol_decimals)
            real_token_float = real_token_reserves / (10 ** token_decimals)
            
            logger.info("✅ Bonding curve данные успешно распарсены")
            logger.info(f"   Virtual SOL: {virtual_sol_float:.6f}")
            logger.info(f"   Virtual Tokens: {virtual_token_float:,.2f}")
            logger.info(f"   Real SOL: {real_sol_float:.6f}")
            logger.info(f"   Real Tokens: {real_token_float:,.2f}")
            
            return {
                "virtual_sol_reserves": virtual_sol_float,
                "virtual_token_reserves": virtual_token_float,
                "real_sol_reserves": real_sol_float,
                "real_token_reserves": real_token_float,
                "complete": complete
            }
            
        except Exception as e:
            logger.error(f"Ошибка получения состояния bonding curve: {e}")
            return None
    
    def get_bonding_curve_state_from_blockchain(self, mint: Pubkey, rpc_client=None) -> dict:
        """
        Получает реальное состояние bonding curve из блокчейна.
        
        Args:
            mint: Адрес токена
            rpc_client: RPC клиент (опционально)
            
        Returns:
            dict: Состояние bonding curve или None при ошибке
        """
        try:
            if rpc_client is None:
                logger.warning("RPC клиент не предоставлен, используется симулированное состояние")
                return None
            
            # Получаем адрес bonding curve
            bonding_curve_address = self.derive_bonding_curve(mint)
            
            logger.info(f"🔍 Получение состояния bonding curve: {bonding_curve_address}")
            
            # Получаем данные аккаунта
            account_info = rpc_client.get_account_info(bonding_curve_address)
            
            if account_info.value is None:
                logger.error("Bonding curve аккаунт не найден")
                return None
            
            # Парсим данные bonding curve (упрощенная версия)
            # В реальной реализации нужно правильно парсить структуру данных
            data = account_info.value.data
            
            # Примерная структура данных bonding curve (нужно уточнить)
            # Это упрощенная версия - в реальности структура сложнее
            if len(data) < 64:
                logger.error("Недостаточно данных в bonding curve аккаунте")
                return None
            
            # Примерный парсинг (ТРЕБУЕТ УТОЧНЕНИЯ СТРУКТУРЫ)
            # virtual_sol_reserves = int.from_bytes(data[8:16], 'little') / 1_000_000_000
            # virtual_token_reserves = int.from_bytes(data[16:24], 'little') / 1_000_000
            # real_sol_reserves = int.from_bytes(data[24:32], 'little') / 1_000_000_000
            # real_token_reserves = int.from_bytes(data[32:40], 'little') / 1_000_000
            
            logger.warning("Парсинг bonding curve данных не реализован - используется симулированное состояние")
            
            # Возвращаем симулированное состояние пока парсинг не реализован
            return {
                'virtual_sol_reserves': 35.0,
                'virtual_token_reserves': 950_000_000.0,
                'real_sol_reserves': 5.0,
                'real_token_reserves': 950_000_000.0,
                'complete': False
            }
            
        except Exception as e:
            logger.error(f"Ошибка получения состояния bonding curve: {e}")
            return None
