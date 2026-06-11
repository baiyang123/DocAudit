from app.services.company_service import CompanyValidator


class FakeTianyanchaClient:
    def __init__(self, dishonest_result):
        self.dishonest_result = dishonest_result

    def verify_company_name(self, name):
        return {
            "valid": True,
            "official_name": name,
            "match_type": "exact",
            "confidence": "high",
            "reason": "公司名称与工商信息完全一致",
            "info": {"name": name},
        }

    def search_dishonest_person(self, keyword, page_size=5, page_num=1):
        return self.dishonest_result


def build_validator(dishonest_result):
    validator = CompanyValidator(api_token="fake-token")
    validator.client = FakeTianyanchaClient(dishonest_result)
    return validator


def test_dishonest_hit_marks_company_as_high_risk():
    validator = build_validator({
        "error_code": 0,
        "reason": "ok",
        "result": {
            "total": 1,
            "items": [{
                "iname": "测试公司",
                "casecode": "(2020)测执1号",
                "courtname": "测试法院",
                "performance": "全部未履行",
                "disrupttypename": "有履行能力而拒不履行",
            }],
        },
    })

    results = validator.validate_companies([{"type": "乙方", "name": "测试公司"}], mock_mode=False)

    assert results[0]["status"] == "fail"
    assert results[0]["risk_type"] == "dishonest_executor"
    assert results[0]["dishonest_check"]["status"] == "hit"
    assert "失信被执行人" in results[0]["reason"]


def test_dishonest_no_result_keeps_company_passed():
    validator = build_validator({"error_code": 300000, "reason": "经查无结果"})

    results = validator.validate_companies([{"type": "乙方", "name": "测试公司"}], mock_mode=False)

    assert results[0]["status"] == "pass"
    assert results[0]["dishonest_check"]["status"] == "pass"


def test_dishonest_no_permission_becomes_warning_when_company_passed():
    validator = build_validator({"error_code": 300005, "reason": "无权限访问此api"})

    results = validator.validate_companies([{"type": "乙方", "name": "测试公司"}], mock_mode=False)

    assert results[0]["status"] == "warning"
    assert results[0]["dishonest_check"]["status"] == "warning"
    assert "无权限" in results[0]["reason"]
