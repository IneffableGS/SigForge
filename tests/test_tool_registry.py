import pytest

from sigforge.intelligence.tools.registry import ToolRegistry
from sigforge.intelligence.tools.types import AuthLevel, ToolContext, ToolDef, ToolResult


@pytest.mark.asyncio
async def test_registry_calls_handler_with_valid_args():
    reg = ToolRegistry()

    async def echo(args: dict, ctx: ToolContext) -> ToolResult:
        return ToolResult(ok=True, data={"msg": args["msg"]})

    reg.register(
        ToolDef(
            name="echo",
            description="echo",
            auth_level=AuthLevel.NONE,
            input_schema={
                "type": "object",
                "properties": {"msg": {"type": "string"}},
                "required": ["msg"],
                "additionalProperties": False,
            },
            handler=echo,
        )
    )
    out = await reg.call("echo", {"msg": "hi"}, ToolContext())
    assert out.ok is True
    assert out.data == {"msg": "hi"}


@pytest.mark.asyncio
async def test_registry_rejects_invalid_schema():
    reg = ToolRegistry()

    async def echo(args: dict, ctx: ToolContext) -> ToolResult:
        return ToolResult(ok=True, data=args)

    reg.register(
        ToolDef(
            name="echo",
            description="echo",
            auth_level=AuthLevel.NONE,
            input_schema={
                "type": "object",
                "properties": {"msg": {"type": "string"}},
                "required": ["msg"],
                "additionalProperties": False,
            },
            handler=echo,
        )
    )
    out = await reg.call("echo", {}, ToolContext())
    assert out.ok is False
    assert "msg" in (out.error or "")


@pytest.mark.asyncio
async def test_registry_unknown_tool():
    reg = ToolRegistry()
    out = await reg.call("nope", {}, ToolContext())
    assert out.ok is False
